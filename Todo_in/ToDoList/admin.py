from django.contrib import admin
from unfold.admin import ModelAdmin as UnfoldModelAdmin

from .models import Category, Task, TaskHistory, Notification, CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UnfoldModelAdmin):
    list_display = ("id", "username", "email", "telegram_username", "telegram_id", "is_active", "is_staff")
    search_fields = ("username", "email", "telegram_username", "telegram_id")
    list_filter = ("is_active", "is_staff")


@admin.register(Category)
class CategoryAdmin(UnfoldModelAdmin):
    list_display = ("id", "name", "user", "slug", "color", "created_at")
    search_fields = ("name", "user__username")
    list_filter = ("user",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Task)
class TaskAdmin(UnfoldModelAdmin):
    list_display = ("id", "title", "user", "status", "priority", "due_date", "created_at", "completed_at")
    list_filter = ("status", "priority", "due_date")
    search_fields = ("title", "user__username")
    filter_horizontal = ("categories",)


@admin.register(TaskHistory)
class TaskHistoryAdmin(UnfoldModelAdmin):
    list_display = ("id", "task", "field", "changed_by", "changed_at")
    list_filter = ("field", "changed_at")


@admin.register(Notification)
class NotificationAdmin(UnfoldModelAdmin):
    list_display = ("id", "task", "user", "notification_type", "is_sent", "sent_at")
    list_filter = ("notification_type", "is_sent")
