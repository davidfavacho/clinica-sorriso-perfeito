import copy
import json

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from apps.configuracoes.models import (
    ConfiguracaoClinica,
    HistoricoConfiguracaoClinica,
    _permitir_gravacao_configuracao,
    _permitir_gravacao_historico,
)


APP_LABEL = "configuracoes"
MODELO_CONFIGURACAO = "configuracaoclinica"
MODELO_HISTORICO = "historicoconfiguracaoclinica"

PERMISSAO_VISUALIZAR = "visualizar_configuracoes_clinica"
PERMISSAO_ALTERAR = "alterar_configuracoes_clinica"
PERMISSAO_RESTAURAR = "restaurar_configuracoes_clinica"
PERMISSAO_HISTORICO = "visualizar_historico_configuracoes_clinica"


def _validar_usuario(usuario, codename):
    """Exige usuário autenticado, ativo e com permissão individual."""

    if not usuario or not getattr(usuario, "pk", None):
        raise PermissionDenied("Usuário não autenticado.")

    User = get_user_model()

    try:
        atual = User.objects.select_for_update().get(pk=usuario.pk)
    except (User.DoesNotExist, TypeError, ValueError):
        raise PermissionDenied("Usuário não encontrado.")

    if not atual.is_active:
        raise PermissionDenied("O usuário está inativo.")

    permitido = atual.is_superuser or atual.user_permissions.filter(
        content_type__app_label=APP_LABEL,
        content_type__model=MODELO_CONFIGURACAO
        if codename != PERMISSAO_HISTORICO
        else MODELO_HISTORICO,
        codename=codename,
    ).exists()

    if not permitido:
        raise PermissionDenied(
            "Você não possui permissão para realizar esta operação."
        )

    return atual


def _validar_dados(dados):
    if not isinstance(dados, dict):
        raise ValidationError({
            "dados": "As configurações devem ser um objeto JSON."
        })

    try:
        json.dumps(dados, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError):
        raise ValidationError({
            "dados": "As configurações contêm valores incompatíveis com JSON."
        })

    return copy.deepcopy(dados)


def _validar_motivo(motivo):
    if not isinstance(motivo, str):
        raise ValidationError({"motivo": "Informe um motivo válido."})

    motivo = motivo.strip()

    if len(motivo) > 500:
        raise ValidationError({
            "motivo": "O motivo deve ter no máximo 500 caracteres."
        })

    if not motivo:
        raise ValidationError({
            "motivo": "O motivo da operação é obrigatório."
        })

    return motivo


def _obter_configuracao_bloqueada():
    return ConfiguracaoClinica.objects.select_for_update().filter(
        chave="principal"
    ).first()


def _salvar_configuracao(configuracao, *, criar=False):
    with _permitir_gravacao_configuracao():
        configuracao.save()


def _registrar_historico(
    *,
    configuracao,
    usuario,
    tipo_evento,
    motivo,
    revisao_anterior,
    revisao_nova,
    campos_alterados,
    dados_anteriores,
    dados_novos,
):
    historico = HistoricoConfiguracaoClinica(
        configuracao=configuracao,
        usuario=usuario,
        tipo_evento=tipo_evento,
        motivo=motivo,
        revisao_anterior=revisao_anterior,
        revisao_nova=revisao_nova,
        campos_alterados=campos_alterados,
        dados_anteriores=dados_anteriores,
        dados_novos=copy.deepcopy(dados_novos),
    )

    with _permitir_gravacao_historico():
        historico.save()

    return historico


def _campos_alterados(anteriores, novos):
    chaves = set(anteriores) | set(novos)

    return sorted(
        chave
        for chave in chaves
        if anteriores.get(chave) != novos.get(chave)
        or (chave in anteriores) != (chave in novos)
    )


def obter_configuracao(*, usuario):
    """Consulta a configuração principal sem criar registros automaticamente."""

    with transaction.atomic():
        _validar_usuario(usuario, PERMISSAO_VISUALIZAR)

        configuracao = _obter_configuracao_bloqueada()

        if configuracao is None:
            return None

        return configuracao


def obter_historico(*, usuario, limite=50):
    """Retorna o histórico mais recente, sem permitir alteração dos registros."""

    if (
        isinstance(limite, bool)
        or not isinstance(limite, int)
        or limite < 1
        or limite > 200
    ):
        raise ValidationError({
            "limite": "O limite deve ser um número entre 1 e 200."
        })

    with transaction.atomic():
        _validar_usuario(usuario, PERMISSAO_HISTORICO)

        return HistoricoConfiguracaoClinica.objects.select_related(
            "usuario",
            "configuracao",
        ).order_by("-criado_em", "-id")[:limite]


def alterar_configuracao(*, usuario, dados, motivo):
    """
    Cria ou altera a configuração principal.

    A gravação e o respectivo histórico acontecem na mesma transação.
    """

    dados = _validar_dados(dados)
    motivo = _validar_motivo(motivo)

    with transaction.atomic():
        usuario_atual = _validar_usuario(usuario, PERMISSAO_ALTERAR)

        configuracao = _obter_configuracao_bloqueada()

        if configuracao is None:
            configuracao_nova = ConfiguracaoClinica(
                chave="principal",
                dados=dados,
                revisao=1,
                criado_por=usuario_atual,
                atualizado_por=usuario_atual,
            )

            try:
                # Trata exclusivamente uma possível colisão da chave única.
                with transaction.atomic():
                    _salvar_configuracao(configuracao_nova, criar=True)

            except IntegrityError:
                configuracao = _obter_configuracao_bloqueada()

                if configuracao is None:
                    raise

            else:
                # Falhas no histórico devem cancelar toda a transação.
                _registrar_historico(
                    configuracao=configuracao_nova,
                    usuario=usuario_atual,
                    tipo_evento=HistoricoConfiguracaoClinica.TipoEvento.CRIACAO,
                    motivo=motivo,
                    revisao_anterior=None,
                    revisao_nova=1,
                    campos_alterados=sorted(dados.keys()),
                    dados_anteriores=None,
                    dados_novos=dados,
                )

                return configuracao_nova

        anteriores = copy.deepcopy(configuracao.dados)
        alterados = _campos_alterados(anteriores, dados)

        if not alterados:
            raise ValidationError(
                "Nenhuma configuração foi alterada."
            )

        revisao_anterior = configuracao.revisao
        configuracao.dados = dados
        configuracao.revisao += 1
        configuracao.atualizado_por = usuario_atual

        _salvar_configuracao(configuracao)

        _registrar_historico(
            configuracao=configuracao,
            usuario=usuario_atual,
            tipo_evento=HistoricoConfiguracaoClinica.TipoEvento.ALTERACAO,
            motivo=motivo,
            revisao_anterior=revisao_anterior,
            revisao_nova=configuracao.revisao,
            campos_alterados=alterados,
            dados_anteriores=anteriores,
            dados_novos=dados,
        )

        return configuracao


def restaurar_configuracao(*, usuario, historico_id, motivo):
    """
    Restaura os dados de uma revisão registrada no histórico.

    A restauração gera uma nova revisão; não apaga nem altera o passado.
    """

    motivo = _validar_motivo(motivo)

    if (
        isinstance(historico_id, bool)
        or not isinstance(historico_id, int)
        or historico_id <= 0
    ):
        raise ValidationError({
            "historico_id": "Informe um registro de histórico válido."
        })

    with transaction.atomic():
        usuario_atual = _validar_usuario(usuario, PERMISSAO_RESTAURAR)

        configuracao = _obter_configuracao_bloqueada()

        if configuracao is None:
            raise ValidationError(
                "Ainda não existe uma configuração para restaurar."
            )

        try:
            historico_origem = HistoricoConfiguracaoClinica.objects.get(
                pk=historico_id,
                configuracao=configuracao,
            )
        except HistoricoConfiguracaoClinica.DoesNotExist:
            raise ValidationError(
                "O registro de histórico não foi encontrado."
            )

        dados_restaurados = _validar_dados(
            historico_origem.dados_novos
        )

        anteriores = copy.deepcopy(configuracao.dados)
        alterados = _campos_alterados(
            anteriores,
            dados_restaurados,
        )

        if not alterados:
            raise ValidationError(
                "A configuração atual já corresponde à revisão selecionada."
            )

        revisao_anterior = configuracao.revisao
        configuracao.dados = dados_restaurados
        configuracao.revisao += 1
        configuracao.atualizado_por = usuario_atual

        _salvar_configuracao(configuracao)

        _registrar_historico(
            configuracao=configuracao,
            usuario=usuario_atual,
            tipo_evento=HistoricoConfiguracaoClinica.TipoEvento.RESTAURACAO,
            motivo=motivo,
            revisao_anterior=revisao_anterior,
            revisao_nova=configuracao.revisao,
            campos_alterados=alterados,
            dados_anteriores=anteriores,
            dados_novos=dados_restaurados,
        )

        return configuracao
