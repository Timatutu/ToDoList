## ToDo List + Telegram Bot (Django + DRF + Celery + Redis + Docker)

### Описание

Проект реализует сервис управления задачами (ToDo List) с бэкендом на **Django + Django REST Framework**, очередью фоновых задач на **Celery + Redis** и телеграм‑ботом на **Aiogram / aiogram‑dialog**.  
Бэкенд и бот связаны через REST API и JWT (SimpleJWT).  

Основные возможности:

- CRUD по задачам и категориям через REST API (`/api/`).
- Пользовательская модель `CustomUser` с полями `telegram_id` и `telegram_username`, все основные сущности (User, Task, Category, TaskHistory, Notification) используют строковые PK (без UUID, без автоинкремента).
- Бот `@ToDoList_TaskWork_bot`:
  - `/start` привязывает Telegram‑аккаунт к текущему пользователю (заполняет `telegram_id` и `telegram_username` через API).
  - Команда `/start` открывает диалог с двумя кнопками: «Мои задачи» и «Новая задача».
  - Просмотр списка задач с указанием категорий и даты создания.
  - Добавление новой задачи через диалог (название, описание, категории, дедлайн).
- Уведомления о наступлении дедлайна реализованы через Celery‑задачу `send_due_task_notifications`, которая отправляет сообщение в Telegram (на `telegram_id` пользователя) и создаёт запись в модели `Notification`.

### Архитектура

- **Сервис `web` (Django + DRF)**  
  - Приложение `ToDoList`:
    - `CustomUser` (наследуется от `AbstractUser`, PK — `CharField`, дополнительные поля: `telegram_id`, `telegram_username`).
    - `Task`, `Category`, `TaskHistory`, `Notification` с PK типа `CharField`, уникальные ключи и индексы.
    - REST API:
      - `/api/auth/login/` — получение JWT access‑токена (SimpleJWT, access в JSON, refresh в cookie).
      - `/api/auth/set-telegram/` — связка текущего пользователя с `telegram_id` и `telegram_username`.
      - `/api/tasks/`, `/api/categories/`, `/api/task-history/`, `/api/notifications/` — CRUD/чтение задач, категорий и уведомлений.
  - Настройки:
    - `TIME_ZONE = 'America/Adak'` согласно ТЗ.
    - БД PostgreSQL, параметры берутся из переменных окружения `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`.
    - `AUTH_USER_MODEL = 'ToDoList.CustomUser'`.
    - Аутентификация через `rest_framework_simplejwt`.
    - `TELEGRAM_BOT_TOKEN` берётся из `BOT_TOKEN` в окружении.

- **Сервис `bot` (Aiogram + aiogram‑dialog)**  
  - Поднимает бота `@ToDoList_TaskWork_bot`.
  - При `/start`:
    - Логинится в Django (`/api/auth/login/` под пользователем `admin`).
    - Отправляет `telegram_id` и `telegram_username` на `/api/auth/set-telegram/`.
    - Открывает диалог выбора действия (просмотреть задачи / создать новую).
  - Использует `API_BASE_URL` (`http://web:8000/api` внутри Docker‑сети) и токен доступа из SimpleJWT.

- **Сервис `worker` (Celery)**  
  - Запускает `celery -A Todo_in.celery worker -l info`.
  - Подключён к Redis (`CELERY_BROKER_URL=redis://redis:6379/0`).
  - Выполняет задачу `send_due_task_notifications`, которая:
    - Находит все задачи с `notification_sent=False`, `due_date` установлен и `reminder_time <= now`.
    - Отправляет HTTP‑запрос к `https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/sendMessage` на `user.telegram_id`.
    - Создаёт запись в `Notification` и помечает `notification_sent=True`.

- **Сервисы инфраструктуры**
  - `db` — PostgreSQL 15.
  - `redis` — Redis 7 (брокер для Celery).

### Как запустить (Docker / docker-compose)

Требуется установленный Docker и Docker Compose.

1. Склонировать репозиторий в `C:\ToDoList` (или любую директорию).
2. В корне создать файл `.env` с переменными:

```env
BOT_TOKEN=8372634509:AAGQY353Aop_LNeoghSF49Rbb3GgaRwVsjw
ADMIN_PASSWORD=2323
```

3. Запустить все сервисы:

```bash
cd C:\ToDoList
docker compose up --build
```

Docker поднимет:

- `db` (PostgreSQL, порт `5432`);
- `redis` (порт `6379`);
- `web` (Django + DRF, порт `8000`);
- `bot` (Aiogram‑бот, использует `@ToDoList_TaskWork_bot`);
- `worker` (Celery worker).

4. После старта:

- Админка Django: `http://localhost:8000/admin/`  
  Логин: `admin`  
  Пароль: `2323`  
  Email: `admin@gmail.com`

- API: `http://localhost:8000/api/`  
  (доступ к эндпоинтам через JWT, токен берётся в боте по `/api/auth/login/`).

- Телеграм‑бот: `@ToDoList_TaskWork_bot`  
  - Отправить `/start`.
  - Бот автоматически привяжет ваш Telegram‑ID (`message.from_user.id`) к пользователю `admin`.
  - Через диалоги можно создавать задачи и смотреть список «Мои задачи».

### Пример тестового сценария

1. Запустите `docker compose up --build`.
2. Откройте `http://localhost:8000/admin/`, залогиньтесь (`admin` / `2323`), убедитесь, что пользователь `admin` существует.
3. В Telegram напишите боту `@ToDoList_TaskWork_bot`, выполните `/start`.
4. Нажмите «Новая задача», укажите название, описание, категорию и дедлайн (формат `YYYY-MM-DD HH:MM`).
5. Нажмите «Мои задачи» — увидите список задач с категориями и датой создания.
6. Для теста уведомления:
   - В админке откройте последнюю задачу, установите поле `Напоминание за` (`reminder_before_due`) в 0 минут, а `Дата выполнения` (`due_date`) на несколько минут вперёд.
   - Через нужное время вызовите задачу `send_due_task_notifications` (через `python manage.py shell` или подключив Celery beat) — в Telegram придёт уведомление.

### Трудности и как решались

1. **Проблемы с Celery и уведомлениями**
   - Поначалу Celery‑таск `send_due_task_notifications` не отправлял уведомления:
     - Первая проблема — в логах Celery появлялось предупреждение `TELEGRAM_TOKEN not set`: в настройках не был проброшен токен бота. Решение: добавить в `settings.py` `TELEGRAM_BOT_TOKEN = os.getenv("BOT_TOKEN")` и прокинуть переменную окружения `BOT_TOKEN` в Docker через `docker-compose.yml`.
     - Вторая проблема — напоминания с `reminder_before_due = 0` никогда не срабатывали: в `Task.reminder_time` была проверка `if self.due_date and self.reminder_before_due`, и при `timedelta(0)` условие не выполнялось. Решение: изменить вычисление `reminder_time` на проверку `is not None`, чтобы 0 минут до дедлайна считался валидным случаем.
     - Третья проблема — валидация `due_date` в `Task.clean()` запрещала сохранять дату в прошлом, из‑за чего при тестировании (когда мы специально выставляли дедлайн в «прошлое») `task.save()` падал с `ValidationError`. Для обхода при отладке использовали `Task.objects.filter(pk=...).update(...)`, чтобы обойти `full_clean()`. В реальном сценарии дедлайн не будет в прошлом, и ошибка не возникает.

2. **Автоматическое присвоение `telegram_id`**
   - Изначально `telegram_id` у `CustomUser` приходилось забивать руками в админке, из‑за чего уведомления не находили нужного пользователя.
   - Решение:
     - Добавлен API‑эндпоинт `POST /api/auth/set-telegram/`, который пишет `telegram_id` и `telegram_username` в `request.user`.
     - В боте, в хендлере `/start`, добавлен вызов `api_client.set_telegram(...)`, который отправляет `from_user.id` и `from_user.username` на бекенд.
     - Теперь привязка Telegram‑аккаунта к пользователю производится автоматически при первом `/start`.

Эти изменения позволили выполнить требования ТЗ: телеграм‑бот автоматически знает, какому пользователю в Django отправлять напоминания, а Celery корректно рассылает уведомления при наступлении даты выполнения задач.  


