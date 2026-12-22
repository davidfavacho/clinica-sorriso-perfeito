from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import transaction

from apps.configuracoes.models import ConfiguracaoClinica
from apps.notificacoes.models import Notificacao


PREFERENCIAS = {
    Notificacao.Tipo.AGENDAMENTO: ("notifyNewAppointment", True),
    Notificacao.Tipo.CANCELAMENTO: ("notifyCancelled", True),
    Notificacao.Tipo.PAGAMENTO: ("notifyPayments", False),
    Notificacao.Tipo.DESPESA: ("notifyExpenses", True),
}


PERMISSOES_DESTINATARIOS = {
    Notificacao.Tipo.AGENDAMENTO: (
        ("agenda", "consulta", "view_consulta"),
    ),
    Notificacao.Tipo.CANCELAMENTO: (
        ("agenda", "consulta", "view_consulta"),
    ),
    Notificacao.Tipo.PAGAMENTO: (
        ("financeiro", "pagamento", "view_pagamento"),
    ),
    Notificacao.Tipo.DESPESA: (
        ("financeiro", "contapagar", "view_contapagar"),
        ("financeiro", "parcelapagar", "view_parcelapagar"),
    ),
}


def notificacao_habilitada(tipo):
    """
    Consulta a preferência global da clínica.

    Se ainda não existir configuração ou uma chave, utiliza o padrão
    definido para aquela preferência.
    """

    preferencia = PREFERENCIAS.get(tipo)

    if preferencia is None:
        return False

    chave, padrao = preferencia

    configuracao = (
        ConfiguracaoClinica.objects
        .filter(chave="principal")
        .only("dados")
        .first()
    )

    if configuracao is None or not isinstance(configuracao.dados, dict):
        return padrao

    valor = configuracao.dados.get(chave, padrao)

    return valor is True


def obter_destinatarios(tipo):
    """
    Retorna somente usuários ativos com permissão direta de visualização.

    Não considera grupos nem concede acesso automático a superusuários.
    """

    regras = PERMISSOES_DESTINATARIOS.get(tipo)

    if not regras:
        return get_user_model().objects.none()

    permissoes = Permission.objects.filter(
        content_type__app_label__in=[
            regra[0] for regra in regras
        ],
        content_type__model__in=[
            regra[1] for regra in regras
        ],
        codename__in=[
            regra[2] for regra in regras
        ],
    )

    # Confirma cada combinação app/model/codename.
    permissoes_validas = []

    for app, modelo, codename in regras:
        permissao = permissoes.filter(
            content_type__app_label=app,
            content_type__model=modelo,
            codename=codename,
        ).first()

        if permissao:
            permissoes_validas.append(permissao.pk)

    if not permissoes_validas:
        return get_user_model().objects.none()

    Usuario = get_user_model()

    return Usuario.objects.filter(
        is_active=True,
        user_permissions__pk__in=permissoes_validas,
    ).distinct()


@transaction.atomic
def criar_notificacoes(
    *,
    tipo,
    titulo,
    mensagem,
    chave_unica,
    referencia_tipo="",
    referencia_id=None,
):
    """
    Cria uma cópia individual da notificação para cada destinatário.

    A chave única por usuário impede duplicação do mesmo evento.
    """

    if tipo not in Notificacao.Tipo.values:
        raise ValueError("Tipo de notificação inválido.")

    if not isinstance(chave_unica, str) or not chave_unica.strip():
        raise ValueError("A chave única da notificação é obrigatória.")

    if len(chave_unica) > 180:
        raise ValueError("A chave única excede 180 caracteres.")

    if not isinstance(titulo, str) or not titulo.strip():
        raise ValueError("O título da notificação é obrigatório.")

    if len(titulo) > 160:
        raise ValueError("O título excede 160 caracteres.")

    if not isinstance(mensagem, str) or not mensagem.strip():
        raise ValueError("A mensagem da notificação é obrigatória.")

    if len(mensagem) > 500:
        raise ValueError("A mensagem excede 500 caracteres.")

    if not notificacao_habilitada(tipo):
        return 0

    destinatarios = obter_destinatarios(tipo)

    criadas = 0

    for usuario in destinatarios.iterator():
        _, criada = Notificacao.objects.get_or_create(
            usuario=usuario,
            chave_unica=chave_unica,
            defaults={
                "tipo": tipo,
                "titulo": titulo.strip(),
                "mensagem": mensagem.strip(),
                "referencia_tipo": referencia_tipo,
                "referencia_id": referencia_id,
            },
        )

        if criada:
            criadas += 1

    return criadas


def validar_usuario_notificacoes(usuario):
    """Impede acesso de usuários anônimos ou inativos."""

    if (
        usuario is None
        or not getattr(usuario, "is_authenticated", False)
        or not getattr(usuario, "is_active", False)
    ):
        from django.core.exceptions import PermissionDenied

        raise PermissionDenied(
            "Usuário não autorizado a acessar notificações."
        )


def listar_notificacoes_usuario(*, usuario, limite=50):
    validar_usuario_notificacoes(usuario)

    return (
        Notificacao.objects
        .filter(usuario=usuario)
        .order_by("-criada_em", "-id")[:limite]
    )


def contar_notificacoes_nao_lidas(*, usuario):
    validar_usuario_notificacoes(usuario)

    return Notificacao.objects.filter(
        usuario=usuario,
        lida=False,
    ).count()


@transaction.atomic
def marcar_notificacao_lida(*, usuario, notificacao_id):
    from django.core.exceptions import PermissionDenied
    from django.utils import timezone

    validar_usuario_notificacoes(usuario)

    notificacao = (
        Notificacao.objects
        .select_for_update()
        .filter(
            pk=notificacao_id,
            usuario=usuario,
        )
        .first()
    )

    if notificacao is None:
        return None

    if not notificacao.lida:
        notificacao.lida = True
        notificacao.lida_em = timezone.now()
        notificacao.save(update_fields=["lida", "lida_em"])

    return notificacao


@transaction.atomic
def marcar_todas_notificacoes_lidas(*, usuario):
    from django.utils import timezone

    validar_usuario_notificacoes(usuario)

    return Notificacao.objects.filter(
        usuario=usuario,
        lida=False,
    ).update(
        lida=True,
        lida_em=timezone.now(),
    )



def agendar_notificacao_apos_commit(**kwargs):
    """
    Agenda a criação das notificações somente após o commit
    da transação que registrou o evento de negócio.
    """
    transaction.on_commit(
        lambda: criar_notificacoes(**kwargs),
        robust=True,
    )
