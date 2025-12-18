from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from rest_framework import viewsets, permissions
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework.views import APIView

from .models import Category, Task, TaskHistory, Notification
from .serializers import (
    CategorySerializer,
    TaskSerializer,
    TaskHistorySerializer,
    NotificationSerializer,
    UserSerializer,
)

User = get_user_model()


class JwtCookieTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["username"] = user.username
        return token


class JwtCookieTokenObtainPairView(TokenObtainPairView):
    serializer_class = JwtCookieTokenObtainPairSerializer

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        refresh = response.data.get("refresh")
        if refresh:
            cookie_name = getattr(settings, "JWT_AUTH_COOKIE", "refresh_token")
            response.set_cookie(
                cookie_name,
                refresh,
                max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
                path="/api/auth/",
                secure=getattr(settings, "JWT_AUTH_COOKIE_SECURE", False),
                httponly=getattr(settings, "JWT_AUTH_COOKIE_HTTP_ONLY", True),
                samesite=getattr(settings, "JWT_AUTH_COOKIE_SAMESITE", "Lax"),
            )
            response.data.pop("refresh", None)
        return response


class JwtCookieLogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        cookie_name = getattr(settings, "JWT_AUTH_COOKIE", "refresh_token")
        refresh_token = request.COOKIES.get(cookie_name)
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
            except Exception:
                pass
        response = Response({"detail": "Logged out"})
        response.delete_cookie(cookie_name, path="/api/auth/")
        return response


class SetTelegramView(APIView):
    """
    POST /api/auth/set-telegram/ с телом {"telegram_id": 123, "telegram_username": "nick"}.
    Требует JWT (бот уже залогинен как admin) и привязывает Telegram к текущему пользователю.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        telegram_id = request.data.get("telegram_id")
        telegram_username = request.data.get("telegram_username")
        if not telegram_id:
            return Response({"detail": "telegram_id is required"}, status=400)
        user = request.user
        user.telegram_id = telegram_id
        if telegram_username:
            user.telegram_username = telegram_username
        user.save(update_fields=["telegram_id", "telegram_username"])
        return Response(UserSerializer(user).data)


class CategoryViewSet(viewsets.ModelViewSet):
    serializer_class = CategorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Category.objects.filter(user=self.request.user).order_by("name")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class TaskViewSet(viewsets.ModelViewSet):
    serializer_class = TaskSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = Task.objects.filter(user=self.request.user).select_related("user").prefetch_related("categories")
        status_param = self.request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)
        category_id = self.request.query_params.get("category")
        if category_id:
            qs = qs.filter(categories__id=category_id)
        return qs

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=False, methods=["get"], url_path="overdue")
    def overdue(self, request):
        qs = self.get_queryset().filter(
            due_date__lt=timezone.now(), status__in=[Task.Status.PENDING, Task.Status.IN_PROGRESS]
        )
        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)


class TaskHistoryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = TaskHistorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return TaskHistory.objects.filter(task__user=self.request.user).select_related("task", "changed_by")


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user).select_related("task", "user")

