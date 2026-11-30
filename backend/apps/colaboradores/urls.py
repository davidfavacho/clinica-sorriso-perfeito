from rest_framework.routers import DefaultRouter

from .views import ColaboradorViewSet


router = DefaultRouter()

router.register(
    r"colaboradores",
    ColaboradorViewSet,
    basename="colaborador"
)

urlpatterns = router.urls
