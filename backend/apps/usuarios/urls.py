from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views
from .api_views import UsuarioViewSet
from .dashboard_views import DashboardPrincipalView


router = DefaultRouter()
router.register("usuarios", UsuarioViewSet, basename="usuario")


urlpatterns = [
    path("auth/csrf/", views.csrf_view, name="auth-csrf"),
    path("auth/login/", views.login_view, name="auth-login"),
    path("auth/me/", views.me_view, name="auth-me"),
    path("auth/logout/", views.logout_view, name="auth-logout"),
    path("dashboard/", DashboardPrincipalView.as_view(), name="dashboard-principal"),
    path("", include(router.urls)),
]
