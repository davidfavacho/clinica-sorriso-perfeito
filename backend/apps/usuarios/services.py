from django.contrib.auth.models import Permission
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction

from .models import HistoricoPermissaoUsuario, Usuario


class ErroServicoPermissoes(Exception):
    """Erro nas operações de concessão e revogação de permissões."""


class PermissaoNaoAutorizada(ErroServicoPermissoes):
    """A operação ou permissão solicitada não é autorizada."""


# Lista inicial de permissões que poderão ser administradas.
# Permissões de exclusão e operações administrativas especiais
# ficam deliberadamente fora desta lista.
PERMISSOES_ESPECIAIS_DOCUMENTACAO_CLINICA = {
    (
        "documentacao_clinica",
        "arquivoclinico",
        "visualizar_historico_arquivoclinico",
    ),
    (
        "documentacao_clinica",
        "arquivoclinico",
        "excluir_arquivoclinico",
    ),
    (
        "documentacao_clinica",
        "arquivoclinico",
        "restaurar_arquivoclinico",
    ),
}


PERMISSOES_ESPECIAIS_SITE_INSTITUCIONAL = {
    (
        "site_institucional",
        "conteudoinstitucional",
        "publicar_conteudo",
    ),
    (
        "site_institucional",
        "conteudoinstitucional",
        "arquivar_conteudo",
    ),
    (
        "site_institucional",
        "imageminstitucional",
        "arquivar_imageminstitucional",
    ),
}


PERMISSOES_ESPECIAIS_CONFIGURACOES = {
    (
        "configuracoes",
        "configuracaoclinica",
        "visualizar_configuracoes_clinica",
    ),
    (
        "configuracoes",
        "configuracaoclinica",
        "alterar_configuracoes_clinica",
    ),
    (
        "configuracoes",
        "configuracaoclinica",
        "restaurar_configuracoes_clinica",
    ),
    (
        "configuracoes",
        "historicoconfiguracaoclinica",
        "visualizar_historico_configuracoes_clinica",
    ),
}


PERMISSOES_DISPONIVEIS = {
    "pacientes": {
        "paciente": {"view", "add", "change"},
    },
    "solicitacoes": {
        "solicitacaoagendamento": {"view", "change"},
    },
    "agenda": {
        "consulta": {"view", "add", "change"},
        "cancelamentoconsulta": {"add"},
    },
    "prontuarios": {
        "prontuario": {"view", "add", "change"},
        "evolucaoclinica": {"view", "add"},
    },
    "documentacao_clinica": {
        "arquivoclinico": {"view", "add", "change"},
    },
    "odontograma": {
        "odontograma": {"view", "add", "change"},
        "registroodontologico": {"view", "add"},
        "procedimentoodontologico": {"view", "add", "change", "relatorio"},
    },
    "financeiro": {
        "contareceber": {"view", "add", "change"},
        "pagamento": {"view", "add", "change"},
        "parcela": {"view", "add", "change"},
        "alocacaopagamento": {"view", "add"},
        "procedimento": {"view", "add", "change"},
        "unidade": {"view", "add", "change"},
        "acessocaixa": {"view", "add", "change"},
        "fornecedor": {"view", "add", "change"},
        "categoriadespesa": {"view", "add", "change"},
        "despesa": {"view", "add", "change"},
        "rateiodespesa": {"view", "add", "change"},
        "contapagar": {"view", "add", "change"},
        "parcelapagar": {"view", "add", "change"},
        "pagamentopagar": {"view", "add"},
        "estornopagamentopagar": {"view", "add"},
        "operadoracartao": {"view", "add", "change"},
        "maquininha": {"view", "add", "change"},
        "taxacartao": {"view", "add", "change"},
        "recebivelcartao": {"view"},
        "estornorecebivelcartao": {"view"},
        "movimentacaocaixa": {"view"},
    },
    "profissionais": {
        "profissional": {"view", "add", "change"},
        "disponibilidadeprofissional": {"view", "add", "change"},
    },
    "colaboradores": {
        "colaborador": {"view", "add", "change"},
    },
    "usuarios": {
        "usuario": {"view"},
    },
    "site_institucional": {
        "conteudoinstitucional": {"view", "add", "change"},
        "historicoconteudoinstitucional": {"view"},
        "imageminstitucional": {"view", "add", "change"},
        "historicoimageminstitucional": {"view"},
    },
}



def _obter_ator_criacao(ator):
    """Valida o responsável por criar a conta, sem exigir gerenciar_usuarios."""
    if not ator or not getattr(ator, "is_authenticated", False):
        raise PermissaoNaoAutorizada(
            "É necessário estar autenticado para criar uma conta."
        )

    try:
        ator_atual = Usuario.objects.get(pk=ator.pk)
    except (Usuario.DoesNotExist, AttributeError):
        raise PermissaoNaoAutorizada(
            "Usuário responsável pela criação não encontrado."
        )

    if not ator_atual.is_active:
        raise PermissaoNaoAutorizada(
            "Usuário inativo não pode criar contas."
        )

    return ator_atual


def _obter_ator_autorizado(ator):
    if not ator or not getattr(ator, "is_authenticated", False):
        raise PermissaoNaoAutorizada(
            "É necessário estar autenticado para alterar permissões."
        )

    try:
        ator_atual = Usuario.objects.get(pk=ator.pk)
    except (Usuario.DoesNotExist, AttributeError):
        raise PermissaoNaoAutorizada(
            "Usuário responsável pela operação não encontrado."
        )

    if not ator_atual.is_active:
        raise PermissaoNaoAutorizada(
            "Usuário inativo não pode alterar permissões."
        )

    if ator_atual.is_superuser:
        return ator_atual

    possui_permissao = ator_atual.user_permissions.filter(
        content_type__app_label="usuarios",
        content_type__model="usuario",
        codename="gerenciar_usuarios",
    ).exists()

    if not possui_permissao:
        raise PermissaoNaoAutorizada(
            "Você não possui autorização para gerenciar permissões."
        )

    return ator_atual


def _obter_permissao_autorizada(permissao):
    if not isinstance(permissao, Permission):
        raise PermissaoNaoAutorizada(
            "Informe uma permissão válida do Django."
        )

    try:
        permissao_atual = (
            Permission.objects
            .select_related("content_type")
            .get(pk=permissao.pk)
        )
    except Permission.DoesNotExist:
        raise PermissaoNaoAutorizada(
            "A permissão solicitada não existe."
        )

    app = permissao_atual.content_type.app_label
    modelo = permissao_atual.content_type.model
    codename = permissao_atual.codename

    # Permissões especiais da documentação clínica possuem
    # nomes próprios e não seguem o padrão operacao_modelo.
    if (app, modelo, codename) in PERMISSOES_ESPECIAIS_DOCUMENTACAO_CLINICA:
        return permissao_atual

    # Permissões do site são delegáveis individualmente.
    if (app, modelo, codename) in PERMISSOES_ESPECIAIS_SITE_INSTITUCIONAL:
        return permissao_atual

    # Permissões das configurações da clínica são delegáveis.
    if (app, modelo, codename) in PERMISSOES_ESPECIAIS_CONFIGURACOES:
        return permissao_atual

    # A permissão de gerenciamento de usuários tem regra exclusiva.
    if (
        app == "usuarios"
        and modelo == "usuario"
        and codename == "gerenciar_usuarios"
    ):
        return permissao_atual

    operacao, separador, nome_modelo = codename.partition("_")

    if not separador:
        raise PermissaoNaoAutorizada(
            "Formato de permissão não reconhecido."
        )

    operacoes_permitidas = (
        PERMISSOES_DISPONIVEIS.get(app, {}).get(modelo, set())
    )

    if operacao not in operacoes_permitidas:
        raise PermissaoNaoAutorizada(
            "Esta permissão não está disponível para concessão."
        )

    if nome_modelo != modelo:
        raise PermissaoNaoAutorizada(
            "A permissão não corresponde ao modelo esperado."
        )

    return permissao_atual


def _alterar_permissao(
    *,
    ator,
    usuario_afetado,
    permissao,
    conceder,
):
    with transaction.atomic():
        ator_atual = _obter_ator_autorizado(ator)

        try:
            afetado = (
                Usuario.objects
                .select_for_update()
                .get(pk=usuario_afetado.pk)
            )
        except (Usuario.DoesNotExist, AttributeError):
            raise ErroServicoPermissoes(
                "Usuário que receberá a alteração não encontrado."
            )

        permissao_atual = _obter_permissao_autorizada(permissao)

        # Documentação clínica permanece exclusiva do superusuário.
        # Prontuários e odontograma comuns podem ser gerenciados por
        # administradores autorizados com gerenciar_usuarios.
        if (
            permissao_atual.content_type.app_label == "documentacao_clinica"
            and not ator_atual.is_superuser
        ):
            raise PermissaoNaoAutorizada(
                "Somente um superusuário pode conceder ou revogar "
                "permissões de documentação clínica."
            )

        eh_permissao_gerenciamento = (
            permissao_atual.content_type.app_label == "usuarios"
            and permissao_atual.content_type.model == "usuario"
            and permissao_atual.codename == "gerenciar_usuarios"
        )

        # Somente superusuário pode conceder ou revogar
        # gerenciar_usuarios, inclusive para si próprio.
        if eh_permissao_gerenciamento and not ator_atual.is_superuser:
            raise PermissaoNaoAutorizada(
                "Somente um superusuário pode conceder ou revogar "
                "a permissão gerenciar_usuarios."
            )

        # Administradores comuns não podem alterar permissões
        # de contas com privilégios de superusuário.
        if afetado.is_superuser and not ator_atual.is_superuser:
            raise PermissaoNaoAutorizada(
                "Somente um superusuário pode alterar permissões "
                "de outro superusuário."
            )

        possuia_antes = afetado.user_permissions.filter(
            pk=permissao_atual.pk
        ).exists()

        estado_desejado = bool(conceder)

        # Operação idempotente: não duplica histórico.
        if possuia_antes == estado_desejado:
            return False

        if estado_desejado:
            afetado.user_permissions.add(permissao_atual)
        else:
            afetado.user_permissions.remove(permissao_atual)

        HistoricoPermissaoUsuario.objects.create(
            usuario_afetado=afetado,
            permissao=permissao_atual,
            alterado_por=ator_atual,
            permissao_anterior=possuia_antes,
            permissao_nova=estado_desejado,
        )

        return True


def conceder_permissao(*, ator, usuario_afetado, permissao):
    """Concede uma permissão individual e registra a auditoria."""
    return _alterar_permissao(
        ator=ator,
        usuario_afetado=usuario_afetado,
        permissao=permissao,
        conceder=True,
    )


def revogar_permissao(*, ator, usuario_afetado, permissao):
    """Revoga uma permissão individual e registra a auditoria."""
    return _alterar_permissao(
        ator=ator,
        usuario_afetado=usuario_afetado,
        permissao=permissao,
        conceder=False,
    )


# Permissões concedidas somente no fluxo de criação de uma nova conta.
# A permissão gerenciar_usuarios nunca faz parte desta matriz.
PERMISSOES_INICIAIS = {
    "ADMIN": {
        ("pacientes", "paciente", "view"),
        ("pacientes", "paciente", "add"),
        ("pacientes", "paciente", "change"),
        ("solicitacoes", "solicitacaoagendamento", "view"),
        ("solicitacoes", "solicitacaoagendamento", "change"),
        ("agenda", "consulta", "view"),
        ("agenda", "consulta", "add"),
        ("agenda", "consulta", "change"),
        ("agenda", "cancelamentoconsulta", "add"),
        ("prontuarios", "prontuario", "view"),
        ("prontuarios", "evolucaoclinica", "view"),
        ("documentacao_clinica", "arquivoclinico", "view"),
        ("odontograma", "odontograma", "view"),
        ("odontograma", "registroodontologico", "view"),
        ("odontograma", "procedimentoodontologico", "view"),
        ("odontograma", "procedimentoodontologico", "relatorio"),
        ("financeiro", "contareceber", "view"),
        ("financeiro", "contareceber", "add"),
        ("financeiro", "contareceber", "change"),
        ("financeiro", "pagamento", "view"),
        ("financeiro", "pagamento", "add"),
        ("financeiro", "pagamento", "change"),
        ("financeiro", "parcela", "view"),
        ("financeiro", "parcela", "add"),
        ("financeiro", "parcela", "change"),
        ("financeiro", "alocacaopagamento", "view"),
        ("financeiro", "alocacaopagamento", "add"),
        ("financeiro", "procedimento", "view"),
        ("financeiro", "procedimento", "add"),
        ("financeiro", "procedimento", "change"),
        ("profissionais", "profissional", "view"),
        ("profissionais", "profissional", "add"),
        ("profissionais", "profissional", "change"),
        ("profissionais", "disponibilidadeprofissional", "view"),
        ("profissionais", "disponibilidadeprofissional", "add"),
        ("profissionais", "disponibilidadeprofissional", "change"),
        ("colaboradores", "colaborador", "view"),
        ("colaboradores", "colaborador", "add"),
        ("colaboradores", "colaborador", "change"),
        ("financeiro", "unidade", "view"),
        ("financeiro", "unidade", "add"),
        ("financeiro", "unidade", "change"),
        ("financeiro", "acessocaixa", "view"),
        ("financeiro", "acessocaixa", "add"),
        ("financeiro", "acessocaixa", "change"),
        ("financeiro", "fornecedor", "view"),
        ("financeiro", "fornecedor", "add"),
        ("financeiro", "fornecedor", "change"),
        ("financeiro", "categoriadespesa", "view"),
        ("financeiro", "categoriadespesa", "add"),
        ("financeiro", "categoriadespesa", "change"),
        ("financeiro", "despesa", "view"),
        ("financeiro", "despesa", "add"),
        ("financeiro", "despesa", "change"),
        ("financeiro", "rateiodespesa", "view"),
        ("financeiro", "rateiodespesa", "add"),
        ("financeiro", "rateiodespesa", "change"),
        ("financeiro", "contapagar", "view"),
        ("financeiro", "contapagar", "add"),
        ("financeiro", "contapagar", "change"),
        ("financeiro", "parcelapagar", "view"),
        ("financeiro", "parcelapagar", "add"),
        ("financeiro", "parcelapagar", "change"),
        ("financeiro", "pagamentopagar", "view"),
        ("financeiro", "pagamentopagar", "add"),
        ("financeiro", "estornopagamentopagar", "view"),
        ("financeiro", "estornopagamentopagar", "add"),
        ("financeiro", "operadoracartao", "view"),
        ("financeiro", "operadoracartao", "add"),
        ("financeiro", "operadoracartao", "change"),
        ("financeiro", "maquininha", "view"),
        ("financeiro", "maquininha", "add"),
        ("financeiro", "maquininha", "change"),
        ("financeiro", "taxacartao", "view"),
        ("financeiro", "taxacartao", "add"),
        ("financeiro", "taxacartao", "change"),
        ("financeiro", "recebivelcartao", "view"),
        ("financeiro", "estornorecebivelcartao", "view"),
        ("financeiro", "movimentacaocaixa", "view"),
        ("usuarios", "usuario", "view"),
    },
    "DENTISTA": {
        ("pacientes", "paciente", "view"),
        ("agenda", "consulta", "view"),
        ("agenda", "consulta", "change"),
        ("prontuarios", "prontuario", "view"),
        ("prontuarios", "evolucaoclinica", "view"),
        ("prontuarios", "evolucaoclinica", "add"),
        ("documentacao_clinica", "arquivoclinico", "view"),
        ("documentacao_clinica", "arquivoclinico", "add"),
        ("documentacao_clinica", "arquivoclinico", "change"),
        ("odontograma", "odontograma", "view"),
        ("odontograma", "odontograma", "add"),
        ("odontograma", "odontograma", "change"),
        ("odontograma", "registroodontologico", "view"),
        ("odontograma", "registroodontologico", "add"),
        ("odontograma", "procedimentoodontologico", "view"),
        ("odontograma", "procedimentoodontologico", "add"),
        ("odontograma", "procedimentoodontologico", "change"),
    },
    "RECEP": {
        ("pacientes", "paciente", "view"),
        ("pacientes", "paciente", "add"),
        ("pacientes", "paciente", "change"),
        ("solicitacoes", "solicitacaoagendamento", "view"),
        ("solicitacoes", "solicitacaoagendamento", "change"),
        ("agenda", "consulta", "view"),
        ("agenda", "consulta", "add"),
        ("agenda", "consulta", "change"),
        ("agenda", "cancelamentoconsulta", "add"),
        ("financeiro", "contareceber", "view"),
        ("financeiro", "pagamento", "view"),
        ("financeiro", "pagamento", "add"),
        ("financeiro", "parcela", "view"),
        ("financeiro", "alocacaopagamento", "view"),
        ("financeiro", "alocacaopagamento", "add"),
        ("financeiro", "procedimento", "view"),
    },
    "ASB": {
        ("agenda", "consulta", "view"),
    },
    "TSB": {
        ("agenda", "consulta", "view"),
    },
    "AUXILIAR_ADMIN": {
        ("pacientes", "paciente", "view"),
        ("pacientes", "paciente", "add"),
        ("pacientes", "paciente", "change"),
        ("agenda", "consulta", "view"),
        ("agenda", "consulta", "add"),
        ("agenda", "consulta", "change"),
    },
    "GERENTE": {
        ("odontograma", "procedimentoodontologico", "relatorio"),
        ("pacientes", "paciente", "view"),
        ("pacientes", "paciente", "add"),
        ("pacientes", "paciente", "change"),
        ("agenda", "consulta", "view"),
        ("agenda", "consulta", "add"),
        ("agenda", "consulta", "change"),
        ("agenda", "cancelamentoconsulta", "add"),
        ("profissionais", "profissional", "view"),
        ("colaboradores", "colaborador", "view"),
        ("financeiro", "contareceber", "view"),
        ("financeiro", "pagamento", "view"),
        ("financeiro", "parcela", "view"),
        ("financeiro", "alocacaopagamento", "view"),
        ("financeiro", "procedimento", "view"),
        ("financeiro", "fornecedor", "view"),
        ("financeiro", "categoriadespesa", "view"),
        ("financeiro", "despesa", "view"),
        ("financeiro", "contapagar", "view"),
        ("financeiro", "parcelapagar", "view"),
        ("financeiro", "rateiodespesa", "view"),
        ("financeiro", "pagamentopagar", "view"),
        ("financeiro", "estornopagamentopagar", "view"),
        ("financeiro", "operadoracartao", "view"),
        ("financeiro", "maquininha", "view"),
        ("financeiro", "taxacartao", "view"),
        ("financeiro", "recebivelcartao", "view"),
        ("financeiro", "estornorecebivelcartao", "view"),
        ("financeiro", "movimentacaocaixa", "view"),
    },
    "FINANCEIRO": {
        ("pacientes", "paciente", "view"),
        ("financeiro", "contareceber", "view"),
        ("financeiro", "contareceber", "add"),
        ("financeiro", "contareceber", "change"),
        ("financeiro", "pagamento", "view"),
        ("financeiro", "pagamento", "add"),
        ("financeiro", "parcela", "view"),
        ("financeiro", "alocacaopagamento", "view"),
        ("financeiro", "alocacaopagamento", "add"),
        ("financeiro", "procedimento", "view"),
        ("financeiro", "procedimento", "add"),
        ("financeiro", "procedimento", "change"),
        ("financeiro", "fornecedor", "view"),
        ("financeiro", "fornecedor", "add"),
        ("financeiro", "fornecedor", "change"),
        ("financeiro", "categoriadespesa", "view"),
        ("financeiro", "categoriadespesa", "add"),
        ("financeiro", "categoriadespesa", "change"),
        ("financeiro", "despesa", "view"),
        ("financeiro", "despesa", "add"),
        ("financeiro", "despesa", "change"),
        ("financeiro", "rateiodespesa", "view"),
        ("financeiro", "rateiodespesa", "add"),
        ("financeiro", "contapagar", "view"),
        ("financeiro", "contapagar", "add"),
        ("financeiro", "contapagar", "change"),
        ("financeiro", "parcelapagar", "view"),
        ("financeiro", "parcelapagar", "add"),
        ("financeiro", "parcelapagar", "change"),
        ("financeiro", "rateiodespesa", "change"),
        ("financeiro", "pagamentopagar", "view"),
        ("financeiro", "pagamentopagar", "add"),
        ("financeiro", "estornopagamentopagar", "view"),
        ("financeiro", "estornopagamentopagar", "add"),
        ("financeiro", "operadoracartao", "view"),
        ("financeiro", "operadoracartao", "add"),
        ("financeiro", "operadoracartao", "change"),
        ("financeiro", "maquininha", "view"),
        ("financeiro", "maquininha", "add"),
        ("financeiro", "maquininha", "change"),
        ("financeiro", "taxacartao", "view"),
        ("financeiro", "taxacartao", "add"),
        ("financeiro", "taxacartao", "change"),
        ("financeiro", "recebivelcartao", "view"),
        ("financeiro", "estornorecebivelcartao", "view"),
        ("financeiro", "movimentacaocaixa", "view"),
    },
    "SERVICOS_GERAIS": set(),
}


def _obter_permissoes_iniciais(usuario):
    if usuario.is_superuser:
        raise PermissaoNaoAutorizada(
            "A matriz inicial não deve ser aplicada a superusuários."
        )

    if usuario.tipo == Usuario.TipoUsuario.ADMINISTRADOR:
        perfil = "ADMIN"
    elif usuario.tipo == Usuario.TipoUsuario.DENTISTA:
        perfil = "DENTISTA"
    elif usuario.tipo == Usuario.TipoUsuario.RECEPCIONISTA:
        perfil = "RECEP"
    elif usuario.tipo == Usuario.TipoUsuario.AUXILIAR:
        try:
            perfil = usuario.perfil_colaborador.cargo
        except ObjectDoesNotExist:
            raise PermissaoNaoAutorizada(
                "A conta auxiliar precisa ter um colaborador vinculado."
            )
        except AttributeError:
            raise PermissaoNaoAutorizada(
                "A conta auxiliar precisa ter um colaborador vinculado."
            )
    else:
        raise PermissaoNaoAutorizada(
            "Não existe matriz inicial para este tipo de usuário."
        )

    if perfil not in PERMISSOES_INICIAIS:
        raise PermissaoNaoAutorizada(
            f"Não existe matriz inicial cadastrada para o perfil {perfil}."
        )

    return PERMISSOES_INICIAIS[perfil]


@transaction.atomic
def conceder_permissoes_iniciais(*, ator, usuario):
    """
    Concede e audita as permissões iniciais de uma conta recém-criada.
    Não é utilizada na atualização de contas existentes.
    """
    ator_atual = _obter_ator_criacao(ator)

    try:
        usuario_atual = (
            Usuario.objects.select_for_update().get(pk=usuario.pk)
        )
    except (Usuario.DoesNotExist, AttributeError):
        raise ErroServicoPermissoes(
            "Usuário recém-criado não foi encontrado."
        )

    permissoes = _obter_permissoes_iniciais(usuario_atual)
    total_concedido = 0

    for app_label, modelo, operacao in sorted(permissoes):
        codename = f"{operacao}_{modelo}"

        try:
            permissao = Permission.objects.get(
                content_type__app_label=app_label,
                content_type__model=modelo,
                codename=codename,
            )
        except Permission.DoesNotExist:
            raise ErroServicoPermissoes(
                f"Permissão necessária não encontrada: "
                f"{app_label}.{modelo}.{codename}."
            )

        if usuario_atual.user_permissions.filter(
            pk=permissao.pk
        ).exists():
            continue

        usuario_atual.user_permissions.add(permissao)

        HistoricoPermissaoUsuario.objects.create(
            usuario_afetado=usuario_atual,
            permissao=permissao,
            alterado_por=ator_atual,
            permissao_anterior=False,
            permissao_nova=True,
        )

        total_concedido += 1

    return total_concedido
