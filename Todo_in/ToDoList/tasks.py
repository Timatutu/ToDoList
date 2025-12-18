from datetime import timedelta
import logging

import requests
from django.conf import settings
from django.utils import timezone
from celery import shared_task

from .models import Task, Notification

logger = logging.getLogger(__name__)


@shared_task
def send_due_task_notifications():
    """
    Находит задачи, для которых наступило время напоминания,
    и отправляет уведомление в Telegram пользователю (поле CustomUser.telegram_id).

    Работает так же, как и раньше с email, но теперь через Bot API.
    """
    now = timezone.now()
    qs = Task.objects.filter(
        notification_sent=False,
        due_date__isnull=False,
        status__in=[Task.Status.PENDING, Task.Status.IN_PROGRESS],
    )

    # Берём токен бота из настроек; удобно задать его через переменную окружения BOT_TOKEN
    bot_token = getattr(settings, "TELEGRAM_BOT_TOKEN", None)
    if not bot_token:
        logger.warning("TELEGRAM_BOT_TOKEN не задан, уведомления в Telegram не будут отправлены")
        return

    for task in qs:
        # reminder_time = due_date - reminder_before_due (уже с учётом TIME_ZONE проекта)
        reminder_time = task.reminder_time
        if not reminder_time or reminder_time > now:
            continue

        chat_id = getattr(task.user, "telegram_id", None)
        if not chat_id:
            logger.warning("У пользователя %s не заполнен telegram_id, пропускаю уведомление", task.user_id)
            continue

        categories = ", ".join(c.name for c in task.categories.all()) or "без категории"
        text = (
            f"Напоминание о задаче:\n\n"
            f"{task.title}\n"
            f"Категории: {categories}\n"
            f"Дедлайн: {timezone.localtime(task.due_date).strftime('%Y-%m-%d %H:%M')}"
        )

        try:
            resp = requests.post(
                f"https://api.telegram.org/bot{bot_token}/sendMessage",
                json={"chat_id": int(chat_id), "text": text},
                timeout=10,
            )
            resp.raise_for_status()
        except Exception as exc:
            logger.exception("Ошибка отправки уведомления в Telegram: %s", exc)
            continue

        Notification.objects.create(
            task=task,
            user=task.user,
            notification_type="telegram_reminder",
            message=text,
            sent_via="telegram",
            is_sent=True,
            sent_at=timezone.now(),
        )
        task.notification_sent = True
        task.save(update_fields=["notification_sent"])


