
from rest_framework.routers import DefaultRouter

from apps.agenda.views import ConsultaViewSet


router = DefaultRouter()

router.register(
    r"consultas",
    ConsultaViewSet,
    basename="consulta"
)

urlpatterns = router.urls
