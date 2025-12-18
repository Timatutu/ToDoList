from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Category, Task, TaskHistory, Notification


User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "email", "telegram_id", "telegram_username", "notification_enabled")
        read_only_fields = ("id", "telegram_id", "telegram_username", "created_at", "updated_at")


class CategorySerializer(serializers.ModelSerializer):
    user = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = Category
        fields = ("id", "name", "slug", "color", "user", "created_at")
        read_only_fields = ("id", "slug", "created_at", "user")


class TaskSerializer(serializers.ModelSerializer):
    user = serializers.PrimaryKeyRelatedField(read_only=True)
    categories = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Category.objects.all(), required=False
    )

    class Meta:
        model = Task
        fields = (
            "id",
            "title",
            "description",
            "user",
            "categories",
            "priority",
            "status",
            "due_date",
            "completed_at",
            "created_at",
            "updated_at",
            "notification_sent",
            "reminder_before_due",
            "is_overdue",
            "reminder_time",
        )
        read_only_fields = ("id", "created_at", "updated_at", "completed_at", "is_overdue", "reminder_time")


class TaskHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskHistory
        fields = "__all__"
        read_only_fields = ("id", "changed_at")


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = "__all__"
        read_only_fields = ("id", "is_sent", "sent_at", "created_at")


