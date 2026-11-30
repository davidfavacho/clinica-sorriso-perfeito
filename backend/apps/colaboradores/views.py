from rest_framework import viewsets

from apps.usuarios.access import usuario_tem_permissao_individual
from .models import Colaborador
from .serializers import ColaboradorSerializer
from .permissions import PermissaoColaborador


class ColaboradorViewSet(viewsets.ModelViewSet):

    serializer_class = ColaboradorSerializer
    permission_classes = [PermissaoColaborador]

    def get_queryset(self):
        usuario = self.request.user

        queryset = Colaborador.objects.select_related("usuario")

        pode_visualizar_inativos = (
            usuario.is_superuser
            or usuario_tem_permissao_individual(
                usuario=usuario,
                app_label="colaboradores",
                modelo="colaborador",
                operacao="change",
            )
        )

        if pode_visualizar_inativos:
            return queryset.all()

        return queryset.filter(ativo=True)

    def perform_destroy(self, instance):
        instance.ativo = False
        instance.save(update_fields=["ativo", "atualizado_em"])
