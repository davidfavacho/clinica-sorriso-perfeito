from django.contrib.auth.models import Permission
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.colaboradores.models import Colaborador
from apps.profissionais.models import Profissional

from .models import HistoricoPermissaoUsuario, Usuario
from .permission_serializers import (
    AlteracaoPermissaoSerializer,
    HistoricoPermissaoSerializer,
)
from .permissions import (
    PermissaoGerenciamentoPermissoesIndividuais,
    PermissaoGerenciamentoUsuarios,
)
from .serializers import UsuarioSerializer
from .services import (
    PERMISSOES_DISPONIVEIS,
    PERMISSOES_ESPECIAIS_DOCUMENTACAO_CLINICA,
    PERMISSOES_ESPECIAIS_SITE_INSTITUCIONAL,
    PERMISSOES_ESPECIAIS_CONFIGURACOES,
    ErroServicoPermissoes,
    conceder_permissao,
    revogar_permissao,
)


def _obter_permissoes_catalogo():
    """Retorna somente permissões explicitamente liberadas."""
    permissoes = []

    for app_label, modelos in PERMISSOES_DISPONIVEIS.items():
        for modelo, operacoes in modelos.items():
            codenames = [
                f"{operacao}_{modelo}"
                for operacao in sorted(operacoes)
            ]

            permissoes.extend(
                Permission.objects.select_related(
                    "content_type"
                ).filter(
                    content_type__app_label=app_label,
                    content_type__model=modelo,
                    codename__in=codenames,
                ).order_by("codename")
            )

    # Permissões especiais da documentação clínica são catalogadas
    # separadamente, sem entrar na matriz automática dos perfis.
    for app_label, modelo, codename in sorted(
        PERMISSOES_ESPECIAIS_DOCUMENTACAO_CLINICA
    ):
        permissoes.extend(
            Permission.objects.select_related(
                "content_type"
            ).filter(
                content_type__app_label=app_label,
                content_type__model=modelo,
                codename=codename,
            )
        )

    # Permissões especiais do site são catalogadas separadamente.
    # Podem ser concedidas por administradores autorizados.
    for app_label, modelo, codename in sorted(
        PERMISSOES_ESPECIAIS_SITE_INSTITUCIONAL
    ):
        permissoes.extend(
            Permission.objects.select_related(
                "content_type"
            ).filter(
                content_type__app_label=app_label,
                content_type__model=modelo,
                codename=codename,
            )
        )

    # Permissões das configurações da clínica são catalogadas
    # separadamente e podem ser delegadas individualmente.
    for app_label, modelo, codename in sorted(
        PERMISSOES_ESPECIAIS_CONFIGURACOES
    ):
        permissoes.extend(
            Permission.objects.select_related(
                "content_type"
            ).filter(
                content_type__app_label=app_label,
                content_type__model=modelo,
                codename=codename,
            )
        )

    return permissoes


def _representar_permissao(permissao, *, concedida, ator):
    permissao_especial_clinica = (
        permissao.content_type.app_label,
        permissao.content_type.model,
        permissao.codename,
    ) in PERMISSOES_ESPECIAIS_DOCUMENTACAO_CLINICA

    especial = (
        (
            permissao.content_type.app_label == "usuarios"
            and permissao.content_type.model == "usuario"
            and permissao.codename == "gerenciar_usuarios"
        )
        or permissao_especial_clinica
    )

    permissao_documentacao_clinica = (
        permissao.content_type.app_label == "documentacao_clinica"
    )

    return {
        "id": permissao.pk,
        "app_label": permissao.content_type.app_label,
        "model": permissao.content_type.model,
        "codename": permissao.codename,
        "nome": permissao.name,
        "concedida": concedida,
        "especial": especial,
        "concedivel": (
            (not especial or ator.is_superuser)
            and (
                not permissao_documentacao_clinica
                or ator.is_superuser
            )
        ),
    }


class UsuarioViewSet(viewsets.ModelViewSet):
    queryset = Usuario.objects.select_related(
        "perfil_profissional",
        "perfil_colaborador",
    ).all()

    serializer_class = UsuarioSerializer

    # Mantida temporariamente para preservar o gerenciamento
    # atual de contas durante a migração das permissões.
    permission_classes = [PermissaoGerenciamentoUsuarios]

    http_method_names = [
        "get",
        "post",
        "patch",
        "head",
        "options",
    ]

    filter_backends = [
        filters.SearchFilter,
        filters.OrderingFilter,
    ]

    search_fields = [
        "email",
        "first_name",
        "last_name",
        "telefone",
        "tipo",
    ]

    ordering_fields = [
        "first_name",
        "last_name",
        "email",
        "tipo",
        "date_joined",
        "is_active",
    ]

    ordering = [
        "first_name",
        "last_name",
    ]

    @action(
        detail=False,
        methods=["get"],
        url_path="cadastros-disponiveis",
    )
    def cadastros_disponiveis(self, request):
        tipo = request.query_params.get("tipo")

        tipos_validos = {
            Usuario.TipoUsuario.DENTISTA,
            Usuario.TipoUsuario.RECEPCIONISTA,
            Usuario.TipoUsuario.AUXILIAR,
        }

        if tipo not in tipos_validos:
            raise ValidationError({
                "tipo": (
                    "Informe um tipo válido: DENTISTA, RECEP ou AUXILIAR."
                )
            })

        cargo = request.query_params.get("cargo")
        cargos_validos = dict(Colaborador.Cargo.choices)

        if cargo and cargo not in cargos_validos:
            raise ValidationError({
                "cargo": "Informe um cargo válido."
            })

        if tipo == Usuario.TipoUsuario.DENTISTA and cargo:
            raise ValidationError({
                "cargo": "Dentistas não utilizam cargo de colaborador."
            })

        if tipo == Usuario.TipoUsuario.RECEPCIONISTA:
            if cargo and cargo != Colaborador.Cargo.RECEPCIONISTA:
                raise ValidationError({
                    "cargo": "Recepcionistas exigem o cargo RECEPCIONISTA."
                })

        if tipo == Usuario.TipoUsuario.AUXILIAR:
            if cargo == Colaborador.Cargo.RECEPCIONISTA:
                raise ValidationError({
                    "cargo": "RECEPCIONISTA não é um perfil auxiliar."
                })

        if tipo == Usuario.TipoUsuario.DENTISTA:
            profissionais = Profissional.objects.filter(
                ativo=True,
                usuario__isnull=True,
            ).order_by("nome_completo")

            dados = [
                {
                    "id": profissional.pk,
                    "nome_completo": profissional.nome_completo,
                    "email": profissional.email,
                    "telefone": profissional.telefone,
                    "especialidade": profissional.especialidade,
                    "especialidade_display": (
                        profissional.get_especialidade_display()
                    ),
                }
                for profissional in profissionais
            ]

            return Response(dados)

        colaboradores = Colaborador.objects.filter(
            ativo=True,
            usuario__isnull=True,
        )

        if tipo == Usuario.TipoUsuario.RECEPCIONISTA:
            colaboradores = colaboradores.filter(
                cargo=Colaborador.Cargo.RECEPCIONISTA,
            )
        else:
            colaboradores = colaboradores.exclude(
                cargo=Colaborador.Cargo.RECEPCIONISTA,
            )

        if cargo:
            colaboradores = colaboradores.filter(cargo=cargo)

        colaboradores = colaboradores.order_by("nome_completo")

        dados = [
            {
                "id": colaborador.pk,
                "nome_completo": colaborador.nome_completo,
                "email": colaborador.email,
                "telefone": colaborador.telefone,
                "cargo": colaborador.cargo,
                "cargo_display": colaborador.get_cargo_display(),
            }
            for colaborador in colaboradores
        ]

        return Response(dados)

    @action(
        detail=False,
        methods=["get"],
        url_path="permissoes/catalogo",
        permission_classes=[
            PermissaoGerenciamentoPermissoesIndividuais
        ],
    )
    def catalogo_permissoes(self, request):
        permissoes = _obter_permissoes_catalogo()

        especial = Permission.objects.select_related(
            "content_type"
        ).filter(
            content_type__app_label="usuarios",
            content_type__model="usuario",
            codename="gerenciar_usuarios",
        ).first()

        if especial:
            permissoes.append(especial)

        dados = []

        for permissao in permissoes:
            item = _representar_permissao(
                permissao,
                concedida=False,
                ator=request.user,
            )
            item.pop("concedida")
            dados.append(item)

        return Response(dados)

    @action(
        detail=True,
        methods=["get", "post"],
        url_path="permissoes",
        permission_classes=[
            PermissaoGerenciamentoPermissoesIndividuais
        ],
    )
    def permissoes(self, request, pk=None):
        usuario = self.get_object()

        if usuario.is_superuser and not request.user.is_superuser:
            raise PermissionDenied(
                "Somente um superusuário pode consultar as permissões "
                "de uma conta de superusuário."
            )

        permissoes = _obter_permissoes_catalogo()

        especial = Permission.objects.select_related(
            "content_type"
        ).filter(
            content_type__app_label="usuarios",
            content_type__model="usuario",
            codename="gerenciar_usuarios",
        ).first()

        if especial:
            permissoes.append(especial)

        ids_permissoes = [p.pk for p in permissoes]

        ids_concedidos = set(
            usuario.user_permissions.filter(
                pk__in=ids_permissoes
            ).values_list("pk", flat=True)
        )

        if request.method == "GET":
            dados = [
                _representar_permissao(
                    permissao,
                    concedida=permissao.pk in ids_concedidos,
                    ator=request.user,
                )
                for permissao in permissoes
            ]
            return Response(dados)

        serializer = AlteracaoPermissaoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            permissao = Permission.objects.select_related(
                "content_type"
            ).get(
                pk=serializer.validated_data["permission_id"]
            )
        except Permission.DoesNotExist:
            raise ValidationError({
                "permission_id": "A permissão informada não existe."
            })

        acao = serializer.validated_data["acao"]

        try:
            if acao == "conceder":
                alterada = conceder_permissao(
                    ator=request.user,
                    usuario_afetado=usuario,
                    permissao=permissao,
                )
            else:
                alterada = revogar_permissao(
                    ator=request.user,
                    usuario_afetado=usuario,
                    permissao=permissao,
                )
        except ErroServicoPermissoes as erro:
            raise PermissionDenied(str(erro))

        usuario.refresh_from_db()

        concedida = usuario.user_permissions.filter(
            pk=permissao.pk
        ).exists()

        return Response(
            {
                "usuario_id": usuario.pk,
                "permission_id": permissao.pk,
                "acao": acao,
                "concedida": concedida,
                "alterada": alterada,
            },
            status=status.HTTP_200_OK,
        )

    @action(
        detail=True,
        methods=["get"],
        url_path="historico-permissoes",
        permission_classes=[
            PermissaoGerenciamentoPermissoesIndividuais
        ],
    )
    def historico_permissoes(self, request, pk=None):
        usuario = self.get_object()

        if usuario.is_superuser and not request.user.is_superuser:
            raise PermissionDenied(
                "Somente um superusuário pode consultar o histórico "
                "de permissões de uma conta de superusuário."
            )

        historico = (
            HistoricoPermissaoUsuario.objects
            .filter(usuario_afetado=usuario)
            .select_related(
                "usuario_afetado",
                "permissao__content_type",
                "alterado_por",
            )
            .order_by("-criado_em", "-id")
        )

        serializer = HistoricoPermissaoSerializer(
            historico,
            many=True,
        )

        return Response(serializer.data)
