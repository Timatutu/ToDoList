import asyncio
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message

from aiogram_dialog import Dialog, DialogManager, StartMode, setup_dialogs
from aiogram_dialog import Window
from aiogram_dialog.widgets.kbd import Button, Row, Select, Back, Cancel
from aiogram_dialog.widgets.text import Const, Format
from aiogram_dialog.widgets.input import MessageInput
from aiogram.fsm.state import State, StatesGroup


# ==============
# API КЛИЕНТ
# ==============


class APIClient:
    def __init__(self, base_url: str, username: str, password: str):
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self._session: Optional[aiohttp.ClientSession] = None
        self._access_token: Optional[str] = None

    async def get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return self._session

    async def login(self) -> None:
        session = await self.get_session()
        resp = await session.post(
            f"{self.base_url}/auth/login/",
            json={"username": self.username, "password": self.password},
        )
        resp.raise_for_status()
        data = await resp.json()
        # access-токен возвращается в JSON, refresh у тебя в cookie (боту пока не нужен)
        self._access_token = data["access"]

    async def _auth_headers(self) -> Dict[str, str]:
        if not self._access_token:
            await self.login()
        return {"Authorization": f"Bearer {self._access_token}"}

    async def set_telegram(self, telegram_id: int, telegram_username: Optional[str] = None):
        session = await self.get_session()
        headers = await self._auth_headers()
        payload = {"telegram_id": telegram_id, "telegram_username": telegram_username}
        resp = await session.post(f"{self.base_url}/auth/set-telegram/", json=payload, headers=headers)
        resp.raise_status = getattr(resp, "raise_for_status", None)
        if callable(resp.raise_status):
            await resp.raise_status()

    async def get_categories(self) -> List[Dict[str, Any]]:
        session = await self.get_session()
        headers = await self._auth_headers()
        resp = await session.get(f"{self.base_url}/categories/", headers=headers)
        resp.raise_for_status()
        return await resp.json()

    async def get_tasks(self) -> List[Dict[str, Any]]:
        session = await self.get_session()
        headers = await self._auth_headers()
        resp = await session.get(f"{self.base_url}/tasks/", headers=headers)
        resp.raise_for_status()
        return await resp.json()

    async def create_task(
        self,
        title: str,
        description: Optional[str],
        category_ids: List[str],
        due_datetime: Optional[datetime],
    ) -> Dict[str, Any]:
        session = await self.get_session()
        headers = await self._auth_headers()
        payload: Dict[str, Any] = {
            "title": title,
            "description": description or "",
            "categories": category_ids,
        }
        if due_datetime is not None:
            # Django DRF ожидает ISO 8601 строку
            payload["due_date"] = due_datetime.isoformat()
        resp = await session.post(f"{self.base_url}/tasks/", json=payload, headers=headers)
        resp.raise_for_status()
        return await resp.json()


# ==============
# STATES
# ==============


class MainSG(StatesGroup):
    main = State()
    list_tasks = State()
    add_title = State()
    add_description = State()
    add_category = State()
    add_due = State()
    done = State()


# ==============
# GETTERS (данные в окна)
# ==============


async def get_tasks_data(dialog_manager: DialogManager, **kwargs):
    api: APIClient = dialog_manager.middleware_data["api_client"]
    tasks = await api.get_tasks()

    # подгружаем категории, чтобы показать имена
    categories = await api.get_categories()
    categories_map = {c["id"]: c["name"] for c in categories}

    lines = []
    for t in tasks:
        t["categories_names"] = ", ".join(
            [categories_map.get(cid, "Без категории") for cid in t.get("categories", [])]
        ) or "Без категорий"
        # форматируем дату создания
        if t.get("created_at"):
            try:
                dt = datetime.fromisoformat(t["created_at"].replace("Z", "+00:00"))
                t["created_at_human"] = dt.strftime("%Y-%m-%d %H:%M")
            except Exception:
                t["created_at_human"] = t["created_at"]
        else:
            t["created_at_human"] = "-"

        lines.append(
            f"• {t['title']} [{t['categories_names']}]\n"
            f"  Создана: {t['created_at_human']}\n"
            f"  Статус: {t['status']}\n"
        )

    tasks_text = "\n\n".join(lines) if lines else "У тебя пока нет задач."
    return {"tasks": tasks, "tasks_text": tasks_text}


async def get_categories_data(dialog_manager: DialogManager, **kwargs):
    api: APIClient = dialog_manager.middleware_data["api_client"]
    categories = await api.get_categories()
    # список кортежей (id, title)
    items = [(c["id"], c["name"]) for c in categories]
    return {"categories": items}


# ==============
# HANDLERS ДЛЯ КНОПОК
# ==============


async def on_show_tasks(
    callback: Any,
    widget: Any,
    dialog_manager: DialogManager,
):
    await dialog_manager.switch_to(MainSG.list_tasks)


async def on_add_task(
    callback: Any,
    widget: Any,
    dialog_manager: DialogManager,
):
    await dialog_manager.start(MainSG.add_title, mode=StartMode.RESET_STACK)


async def save_title(
    message: Message,
    widget: Any,
    dialog_manager: DialogManager,
    **kwargs,
):
    dialog_manager.current_context().dialog_data["title"] = message.text.strip()
    await dialog_manager.next()


async def save_description(
    message: Message,
    widget: Any,
    dialog_manager: DialogManager,
    **kwargs,
):
    text = message.text.strip()
    dialog_manager.current_context().dialog_data["description"] = "" if text == "-" else text
    await dialog_manager.next()


async def on_category_chosen(
    callback: Any,
    widget: Select,
    dialog_manager: DialogManager,
    item_id: str,
):
    dialog_manager.current_context().dialog_data.setdefault("categories", [])
    dialog_manager.current_context().dialog_data["categories"] = [item_id]
    await dialog_manager.next()


async def save_due(
    message: Message,
    widget: Any,
    dialog_manager: DialogManager,
    **kwargs,
):
    text = message.text.strip()
    due: Optional[datetime]
    if not text or text.lower() in {"нет", "no", "n"}:
        due = None
    else:
        # ожидаем формат YYYY-MM-DD HH:MM
        try:
            due = datetime.strptime(text, "%Y-%m-%d %H:%M")
        except ValueError:
            await message.answer("Неверный формат даты. Пример: 2025-12-31 18:30. Попробуй ещё раз.")
            return
    dialog_manager.current_context().dialog_data["due"] = due

    # создаём задачу через API
    api: APIClient = dialog_manager.middleware_data["api_client"]
    data = dialog_manager.current_context().dialog_data

    created = await api.create_task(
        title=data["title"],
        description=data.get("description"),
        category_ids=data.get("categories", []),
        due_datetime=due,
    )

    await message.answer(
        f"✅ Задача создана:\n\n"
        f"<b>{created['title']}</b>\n"
        f"Категории: {', '.join(str(c) for c in created.get('categories', [])) or 'без категорий'}\n"
        f"Создана: {created.get('created_at')}"
    )

    await dialog_manager.done()


# ==============
# DIALOG WINDOWS
# ==============


main_window = Window(
    Const("Привет! Это ToDo бот.\nВыбери действие:"),
    Row(
        Button(Const("📋 Мои задачи"), id="tasks", on_click=on_show_tasks),
        Button(Const("➕ Новая задача"), id="add", on_click=on_add_task),
    ),
    state=MainSG.main,
)

tasks_window = Window(
    Const("Твои задачи:"),
    Format("{tasks_text}"),
    Back(Const("⬅ Назад")),
    getter=get_tasks_data,
    state=MainSG.list_tasks,
)

add_title_window = Window(
    Const("Введи название задачи:"),
    Row(Cancel(Const("Отмена"))),
    MessageInput(save_title),
    state=MainSG.add_title,
)

add_description_window = Window(
    Const("Введи описание (или напиши «-», если без описания):"),
    Row(Back(Const("⬅ Назад")), Cancel(Const("Отмена"))),
    MessageInput(save_description),
    state=MainSG.add_description,
)

add_category_window = Window(
    Const("Выбери категорию для задачи:"),
    Select(
        Format("{item[1]}"),
        id="cat",
        item_id_getter=lambda x: x[0],
        items="categories",
        on_click=on_category_chosen,
    ),
    Row(Back(Const("⬅ Назад")), Cancel(Const("Отмена"))),
    getter=get_categories_data,
    state=MainSG.add_category,
)

add_due_window = Window(
    Const(
        "Введи дедлайн в формате YYYY-MM-DD HH:MM\n"
        "Или напиши «нет», если без дедлайна."
    ),
    Row(Back(Const("⬅ Назад")), Cancel(Const("Отмена"))),
    MessageInput(save_due),
    state=MainSG.add_due,
)


dialog = Dialog(
    main_window,
    tasks_window,
    add_title_window,
    add_description_window,
    add_category_window,
    add_due_window,
)


# ==============
# BOT SETUP
# ==============


async def main():
    bot_token = os.getenv("BOT_TOKEN")
    api_base = os.getenv("API_BASE_URL", "http://127.0.0.1:8000/api")
    api_user = os.getenv("API_USERNAME")
    api_password = os.getenv("API_PASSWORD")

    if not bot_token or not api_user or not api_password:
        raise RuntimeError("Set BOT_TOKEN, API_USERNAME, API_PASSWORD")

    api_client = APIClient(api_base, api_user, api_password)

    bot = Bot(token=bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(dialog)
    setup_dialogs(dp)

    @dp.message(CommandStart())
    async def cmd_start(message: Message, dialog_manager: DialogManager):
        try:
            await api_client.set_telegram(
                telegram_id=message.from_user.id,
                telegram_username=message.from_user.username,
            )
        except Exception:
            pass
        await dialog_manager.start(MainSG.main, mode=StartMode.RESET_STACK)

    # прокидываем api_client во все диалоги через middleware data
    @dp.update.outer_middleware()
    async def api_middleware(handler, event, data):
        data["api_client"] = api_client
        return await handler(event, data)

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())


