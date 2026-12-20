from django.db import transaction
from django.db.models import Subquery

from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import viewsets, mixins
from rest_framework.decorators import action
from rest_framework.exceptions import (
    PermissionDenied,
    ValidationError,
)
from rest_framework.response import Response

from apps.odontograma.models import (
    Odontograma,
    Dente,
    FaceDentaria,
    RegistroOdontologico,
    ProcedimentoOdontologico,
    HistoricoProcedimentoOdontologico,
    HistoricoOdontograma,
)

from apps.odontograma.serializers import (
    OdontogramaSerializer,
    DenteSerializer,
    FaceDentariaSerializer,
    RegistroOdontologicoSerializer,
    ProcedimentoOdontologicoSerializer,
    HistoricoProcedimentoOdontologicoSerializer,
    HistoricoOdontogramaSerializer,
)

from apps.odontograma.permissions import PermissaoOdontograma
from apps.profissionais.models import Profissional
from apps.prontuarios.access import (
    dentista_tem_vinculo_assistencial,
    evolucoes_validas_do_profissional,
)


class OdontogramaBaseViewSet:

    permission_classes = [PermissaoOdontograma]

    def usuario_eh_admin(self):
        return self.request.user.tipo == "ADMIN"

    def usuario_eh_dentista(self):
        return self.request.user.tipo == "DENTISTA"

    def get_profissional_autenticado(self):

        profissional = Profissional.objects.filter(
            usuario=self.request.user,
            ativo=True
        ).first()

        if not profissional:
            raise PermissionDenied(
                "Não existe um cadastro profissional ativo "
                "vinculado ao usuário autenticado."
            )

        return profissional

    def validar_acesso_odontograma(self, odontograma):

        if not self.usuario_eh_dentista():
            raise PermissionDenied(
                "Somente um dentista pode executar esta operação clínica."
            )

        profissional = self.get_profissional_autenticado()

        autorizado = dentista_tem_vinculo_assistencial(
            prontuario_id=odontograma.prontuario_id,
            profissional=profissional,
        )

        if not autorizado:
            raise PermissionDenied(
                "É necessária uma evolução clínica válida para acessar "
                "o odontograma deste paciente."
            )

    def filtrar_queryset_por_vinculo(
        self,
        queryset,
        campo_prontuario,
    ):
        if not self.usuario_eh_dentista():
            return queryset.none()

        profissional = Profissional.objects.filter(
            usuario=self.request.user,
            ativo=True,
        ).first()

        if not profissional:
            return queryset.none()

        prontuarios_validos = (
            evolucoes_validas_do_profissional(profissional)
            .values("prontuario_id")
        )

        return queryset.filter(**{
            f"{campo_prontuario}__in": Subquery(prontuarios_validos)
        })

    def get_serializer(self, *args, **kwargs):

        serializer = super().get_serializer(*args, **kwargs)

        # Em listagens, o DRF utiliza ListSerializer.
        # O serializer interno fica disponível em "child".
        serializer_base = getattr(
            serializer,
            "child",
            serializer
        )

        # O dentista não escolhe o profissional pelo frontend.
        # O backend identifica automaticamente o profissional.
        if (
            self.usuario_eh_dentista()
            and "profissional" in serializer_base.fields
        ):
            serializer_base.fields["profissional"].read_only = True

        return serializer


class OdontogramaViewSet(
    OdontogramaBaseViewSet,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet
):

    serializer_class = OdontogramaSerializer

    def get_queryset(self):

        queryset = Odontograma.objects.select_related(
            "prontuario",
            "prontuario__paciente"
        )

        if self.usuario_eh_admin():
            return queryset

        return self.filtrar_queryset_por_vinculo(
            queryset,
            "prontuario_id",
        )

    def perform_create(self, serializer):

        prontuario = serializer.validated_data["prontuario"]

        paciente = prontuario.paciente

        if self.usuario_eh_dentista():

            profissional = self.get_profissional_autenticado()

            autorizado = dentista_tem_vinculo_assistencial(
                prontuario_id=prontuario.pk,
                profissional=profissional,
            )

            if not autorizado:
                raise PermissionDenied(
                    "É necessária uma evolução clínica válida para "
                    "criar um odontograma para este paciente."
                )

        with transaction.atomic():

            odontograma = serializer.save()

            HistoricoOdontograma.objects.create(
                odontograma=odontograma,
                profissional=self.get_profissional_autenticado(),
                usuario=self.request.user,
                observacoes_anteriores="",
                observacoes_novas=odontograma.observacoes,
                acao="CRIACAO"
            )

    def perform_update(self, serializer):

        self.validar_acesso_odontograma(serializer.instance)

        from apps.odontograma.services import (
            atualizar_observacoes_odontograma,
        )

        try:
            odontograma = atualizar_observacoes_odontograma(
                odontograma_id=serializer.instance.pk,
                observacoes=serializer.validated_data.get(
                    "observacoes",
                    serializer.instance.observacoes
                ),
                profissional=self.get_profissional_autenticado(),
                usuario=self.request.user
            )

        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)
            raise ValidationError(exc.messages)

        serializer.instance = odontograma


class DenteViewSet(
    viewsets.ReadOnlyModelViewSet
):

    serializer_class = DenteSerializer
    permission_classes = [PermissaoOdontograma]

    queryset = Dente.objects.prefetch_related("faces").filter(
        ativo=True
    ).order_by("codigo_fdi")


class FaceDentariaViewSet(
    viewsets.ReadOnlyModelViewSet
):

    serializer_class = FaceDentariaSerializer
    permission_classes = [PermissaoOdontograma]

    queryset = FaceDentaria.objects.select_related(
        "dente"
    ).filter(
        dente__ativo=True
    ).order_by(
        "dente__codigo_fdi",
        "nome"
    )


class RegistroOdontologicoViewSet(
    OdontogramaBaseViewSet,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet
):

    serializer_class = RegistroOdontologicoSerializer

    def get_queryset(self):

        queryset = RegistroOdontologico.objects.select_related(
            "odontograma",
            "odontograma__prontuario",
            "odontograma__prontuario__paciente",
            "dente",
            "face",
            "profissional"
        )

        if self.usuario_eh_admin():
            return queryset

        return self.filtrar_queryset_por_vinculo(
            queryset,
            "odontograma__prontuario_id",
        )

    def perform_create(self, serializer):

        odontograma = serializer.validated_data["odontograma"]

        self.validar_acesso_odontograma(odontograma)

        serializer.save(
            profissional=self.get_profissional_autenticado(),
            registrado_por=self.request.user
        )


class ProcedimentoOdontologicoViewSet(
    OdontogramaBaseViewSet,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet
):

    serializer_class = ProcedimentoOdontologicoSerializer

    def get_queryset(self):

        queryset = ProcedimentoOdontologico.objects.select_related(
            "odontograma",
            "odontograma__prontuario",
            "odontograma__prontuario__paciente",
            "dente",
            "profissional"
        ).prefetch_related(
            "historico",
            "historico__profissional"
        )

        if self.usuario_eh_admin():
            return queryset

        return self.filtrar_queryset_por_vinculo(
            queryset,
            "odontograma__prontuario_id",
        )

    def perform_create(self, serializer):

        odontograma = serializer.validated_data["odontograma"]

        self.validar_acesso_odontograma(odontograma)

        serializer.save(
            profissional=self.get_profissional_autenticado(),
            registrado_por=self.request.user
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="alterar-status"
    )
    def alterar_status(self, request, pk=None):

        procedimento = self.get_object()

        novo_status = request.data.get("status")
        observacao = request.data.get("observacao", "")

        if novo_status not in dict(
            ProcedimentoOdontologico.STATUS_CHOICES
        ):
            raise ValidationError({
                "status": "Informe um status válido."
            })

        self.validar_acesso_odontograma(procedimento.odontograma)
        profissional = self.get_profissional_autenticado()

        try:

            procedimento.mudar_status(
                novo_status=novo_status,
                profissional=profissional,
                observacao=observacao,
                registrado_por=request.user
            )

        except DjangoValidationError as exc:

            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)

            raise ValidationError(exc.messages)

        procedimento.refresh_from_db()

        return Response(
            self.get_serializer(procedimento).data
        )


class HistoricoProcedimentoViewSet(
    OdontogramaBaseViewSet,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet
):

    serializer_class = HistoricoProcedimentoOdontologicoSerializer

    def get_queryset(self):

        queryset = HistoricoProcedimentoOdontologico.objects.select_related(
            "procedimento",
            "procedimento__odontograma",
            "procedimento__odontograma__prontuario",
            "procedimento__odontograma__prontuario__paciente",
            "profissional"
        )

        if self.usuario_eh_admin():
            return queryset

        return self.filtrar_queryset_por_vinculo(
            queryset,
            "procedimento__odontograma__prontuario_id",
        )


class HistoricoOdontogramaViewSet(
    OdontogramaBaseViewSet,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet
):

    serializer_class = HistoricoOdontogramaSerializer

    def get_queryset(self):

        queryset = HistoricoOdontograma.objects.select_related(
            "odontograma",
            "odontograma__prontuario",
            "odontograma__prontuario__paciente",
            "usuario"
        )

        if self.usuario_eh_admin():
            return queryset

        return self.filtrar_queryset_por_vinculo(
            queryset,
            "odontograma__prontuario_id",
        )
