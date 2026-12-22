from rest_framework import status, viewsets
from rest_framework.response import Response

from apps.usuarios.access import usuario_tem_permissao_individual
from .models import Profissional
from .serializers import (
    ProfissionalSerializer,
    ProfissionalResumoSerializer,
    ProfissionalResumoComDisponibilidadeSerializer,
)
from .permissions import PermissaoProfissional


class ProfissionalViewSet(viewsets.ModelViewSet):

    serializer_class = ProfissionalSerializer
    permission_classes = [PermissaoProfissional]

    def get_serializer_class(self):
        usuario = self.request.user

        # A listagem sempre utiliza apenas os campos necessários à interface.
        if self.action == "list":
            return ProfissionalResumoSerializer

        # Dados cadastrais completos somente para quem pode alterar
        # o cadastro ou para o superusuário.
        if self.action == "retrieve":
            pode_visualizar_dados_completos = (
                usuario.is_superuser
                or usuario_tem_permissao_individual(
                    usuario=usuario,
                    app_label="profissionais",
                    modelo="profissional",
                    operacao="change",
                )
            )

            if not pode_visualizar_dados_completos:
                pode_visualizar_disponibilidades = (
                    usuario_tem_permissao_individual(
                        usuario,
                        "profissionais",
                        "disponibilidadeprofissional",
                        "view",
                    )
                )

                if pode_visualizar_disponibilidades:
                    return ProfissionalResumoComDisponibilidadeSerializer

                return ProfissionalResumoSerializer

        # Cadastro e edição continuam usando o serializer completo
        # para validar e salvar todos os campos permitidos.
        return ProfissionalSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)

        headers = self.get_success_headers(serializer.data)

        resposta = ProfissionalResumoSerializer(
            serializer.instance,
            context=self.get_serializer_context(),
        )

        return Response(
            resposta.data,
            status=status.HTTP_201_CREATED,
            headers=headers,
        )

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()

        serializer = self.get_serializer(
            instance,
            data=request.data,
            partial=partial,
        )
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)

        if getattr(instance, "_prefetched_objects_cache", None):
            instance._prefetched_objects_cache = {}

        resposta = ProfissionalResumoSerializer(
            serializer.instance,
            context=self.get_serializer_context(),
        )

        return Response(resposta.data)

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
