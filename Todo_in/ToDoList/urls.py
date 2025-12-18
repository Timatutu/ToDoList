from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    CategoryViewSet,
    TaskViewSet,
    NotificationViewSet,
    TaskHistoryViewSet,
    JwtCookieTokenObtainPairView,
    JwtCookieLogoutView,
    SetTelegramView,
)

router = DefaultRouter()
router.register(r"categories", CategoryViewSet, basename="category")
router.register(r"tasks", TaskViewSet, basename="task")
router.register(r"notifications", NotificationViewSet, basename="notification")
router.register(r"task-history", TaskHistoryViewSet, basename="task-history")

urlpatterns = [
    path("auth/login/", JwtCookieTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("auth/logout/", JwtCookieLogoutView.as_view(), name="token_logout"),
    path("auth/set-telegram/", SetTelegramView.as_view(), name="set_telegram"),
    path("", include(router.urls)),
]

