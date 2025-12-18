import hashlib
from datetime import datetime, timedelta
from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError
import string
import secrets
from django.contrib.auth.models import AbstractUser, Group, Permission


def generate_unique_key(length=20):
    characters = string.ascii_letters + string.digits
    return ''.join(secrets.choice(characters) for _ in range(length))


def generate_id():
    return generate_unique_key(20)


class CustomUser(AbstractUser):
    id = models.CharField(
        primary_key=True,
        max_length=20,
        default=generate_id,
        editable=False
    )
    
    telegram_id = models.BigIntegerField(
        unique=True,
        null=True,
        blank=True,
        verbose_name="Telegram ID"
    )
    
    telegram_username = models.CharField(
        max_length=32,
        null=True,
        blank=True,
        verbose_name="Telegram Username"
    )
    
    notification_enabled = models.BooleanField(
        default=True,
        verbose_name="Включить уведомления"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата создания"
    )
    
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Дата обновления"
    )
    
    groups = models.ManyToManyField(
        Group,
        verbose_name='groups',
        blank=True,
        help_text='The groups this user belongs to. A user will get all permissions granted to each of their groups.',
        related_name="todolist_user_set",  
        related_query_name="todolist_user",
    )
    
    user_permissions = models.ManyToManyField(
        Permission,
        verbose_name='user permissions',
        blank=True,
        help_text='Specific permissions for this user.',
        related_name="todolist_user_set",  
        related_query_name="todolist_user",
    )
    
    class Meta:
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"
        db_table = 'todolist_users' 
    
    def __str__(self):
        return f"{self.username} ({self.telegram_username or 'без Telegram'})"
    
class Category(models.Model):
    id = models.CharField(
        primary_key=True,
        max_length=20,
        default=generate_id,
        editable=False
    )
    
    name = models.CharField(
        max_length=100,
        verbose_name="Название категории",
        unique=True
    )
    
    slug = models.SlugField(
        max_length=100,
        unique=True,
        verbose_name="URL-адрес"
    )
    
    color = models.CharField(
        max_length=7,
        default="#3498db",
        verbose_name="Цвет (HEX)"
    )
    
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='categories',
        verbose_name="Пользователь"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата создания"
    )
    
    class Meta:
        verbose_name = "Категория"
        verbose_name_plural = "Категории"
        ordering = ['name']
        db_table = 'todolist_category'
        constraints = [
            models.UniqueConstraint(
                fields=['name', 'user'],
                name='unique_category_per_user'
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.user.username})"
    
    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name)[:90]  
            timestamp = int(timezone.now().timestamp())
            self.slug = f"{base_slug}-{timestamp}"
        
        if Category.objects.filter(slug=self.slug, user=self.user).exclude(pk=self.pk).exists():
            timestamp = int(timezone.now().timestamp())
            self.slug = f"{self.slug}-{timestamp}"
        
        super().save(*args, **kwargs)


class Task(models.Model):
    class Priority(models.TextChoices):
        LOW = 'low', 'Низкий'
        MEDIUM = 'medium', 'Средний'
        HIGH = 'high', 'Высокий'
    
    class Status(models.TextChoices):
        PENDING = 'pending', 'Ожидает'
        IN_PROGRESS = 'in_progress', 'В процессе'
        COMPLETED = 'completed', 'Завершена'
        CANCELLED = 'cancelled', 'Отменена'
    
    id = models.CharField(
        primary_key=True,
        max_length=20,
        default=generate_id,
        editable=False
    )
    
    title = models.CharField(
        max_length=200,
        verbose_name="Название задачи"
    )
    
    description = models.TextField(
        blank=True,
        null=True,
        verbose_name="Описание"
    )
    
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='tasks',
        verbose_name="Пользователь"
    )
    
    categories = models.ManyToManyField(
        Category,
        related_name='tasks',
        blank=True,
        verbose_name="Категории"
    )
    
    priority = models.CharField(
        max_length=10,
        choices=Priority.choices,
        default=Priority.MEDIUM,
        verbose_name="Приоритет"
    )
    
    status = models.CharField(
        max_length=15,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="Статус"
    )
    
    due_date = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Дата выполнения"
    )
    
    completed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Дата завершения"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата создания"
    )
    
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Дата обновления"
    )
    
    # Поля для Celery уведомлений
    notification_sent = models.BooleanField(
        default=False,
        verbose_name="Уведомление отправлено"
    )
    
    reminder_before_due = models.DurationField(
        null=True,
        blank=True,
        default=timedelta(hours=1),
        verbose_name="Напоминание за"
    )
    
    class Meta:
        verbose_name = "Задача"
        verbose_name_plural = "Задачи"
        ordering = ['-created_at']
        db_table = 'todolist_task'
        indexes = [
            models.Index(fields=['user', 'status']),
            models.Index(fields=['due_date']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f"{self.title} ({self.user.username})"
    
    def clean(self):
        if self.due_date and self.due_date < timezone.now():
            raise ValidationError({
                'due_date': 'Дата выполнения не может быть в прошлом'
            })
        
        if self.status == self.Status.COMPLETED and not self.completed_at:
            self.completed_at = timezone.now()
        elif self.status != self.Status.COMPLETED and self.completed_at:
            self.completed_at = None
    
    def save(self, *args, **kwargs):
        if self.status == self.Status.COMPLETED and not self.completed_at:
            self.completed_at = timezone.now()
        elif self.status != self.Status.COMPLETED and self.completed_at:
            self.completed_at = None
        
        original = None
        if self.pk:
            try:
                original = Task.objects.get(pk=self.pk)
                if original.due_date != self.due_date:
                    self.notification_sent = False
            except Task.DoesNotExist:
                pass
        
        self.full_clean()
        super().save(*args, **kwargs)
    
    @property
    def is_overdue(self):
        if self.due_date and self.status not in [self.Status.COMPLETED, self.Status.CANCELLED]:
            return timezone.now() > self.due_date
        return False
    
    @property
    def reminder_time(self):
        """
        Время, когда нужно отправить напоминание.
        Даже если reminder_before_due == 0, напоминание должно сработать в момент дедлайна.
        """
        if self.due_date is not None and self.reminder_before_due is not None:
            return self.due_date - self.reminder_before_due
        return None


class TaskHistory(models.Model):
    id = models.CharField(
        primary_key=True,
        max_length=20,
        default=generate_id,
        editable=False
    )
    
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='history',
        verbose_name="Задача"
    )
    
    field = models.CharField(
        max_length=50,
        verbose_name="Измененное поле"
    )
    
    old_value = models.TextField(
        null=True,
        blank=True,
        verbose_name="Старое значение"
    )
    
    new_value = models.TextField(
        null=True,
        blank=True,
        verbose_name="Новое значение"
    )
    
    changed_by = models.ForeignKey(
        CustomUser,
        on_delete=models.SET_NULL,
        null=True,
        verbose_name="Кем изменено"
    )
    
    changed_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата изменения"
    )
    
    class Meta:
        verbose_name = "История задачи"
        verbose_name_plural = "Истории задач"
        ordering = ['-changed_at']
        db_table = 'todolist_taskhistory'

    def __str__(self):
        return f"Изменение {self.field} в задаче {self.task.title}"


class Notification(models.Model):
    id = models.CharField(
        primary_key=True,
        max_length=20,
        default=generate_id,
        editable=False
    )
    
    task = models.ForeignKey(
        Task,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name="Задача"
    )
    
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='notifications',
        verbose_name="Пользователь"
    )
    
    notification_type = models.CharField(
        max_length=50,
        verbose_name="Тип уведомления"
    )
    
    message = models.TextField(
        verbose_name="Сообщение"
    )
    
    sent_via = models.CharField(
        max_length=20,
        choices=[
            ('telegram', 'Telegram'),
            ('email', 'Email'),
            ('push', 'Push'),
        ],
        default='telegram',
        verbose_name="Способ отправки"
    )
    
    is_sent = models.BooleanField(
        default=False,
        verbose_name="Отправлено"
    )
    
    sent_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="Время отправки"
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Дата создания"
    )
    
    class Meta:
        verbose_name = "Уведомление"
        verbose_name_plural = "Уведомления"
        ordering = ['-created_at']
        db_table = 'todolist_notification'
        
    def __str__(self):
        return f"Уведомление для {self.user.username} о задаче {self.task.title}"