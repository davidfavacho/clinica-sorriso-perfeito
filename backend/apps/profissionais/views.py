from rest_framework import viewsets

from apps.usuarios.access import usuario_tem_permissao_individual
from .models import Profissional
from .serializers import ProfissionalSerializer
from .permissions import PermissaoProfissional


class ProfissionalViewSet(viewsets.ModelViewSet):

    serializer_class = ProfissionalSerializer
    permission_classes = [PermissaoProfissional]

    def get_queryset(self):
        usuario = self.request.user

        queryset = Profissional.objects.select_related(
            "usuario"
        ).prefetch_related(
            "disponibilidades"
        )

        pode_visualizar_inativos = (
            usuario.is_superuser
            or usuario_tem_permissao_individual(
                usuario=usuario,
                app_label="profissionais",
                modelo="profissional",
                operacao="change",
            )
        )

        if pode_visualizar_inativos:
            return queryset.all()

        return queryset.filter(ativo=True)

    def perform_destroy(self, instance):
        instance.ativo = False
        instance.save(update_fields=["ativo", "atualizado_em"])
