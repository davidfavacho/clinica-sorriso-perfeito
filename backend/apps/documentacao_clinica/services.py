from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.usuarios.access import usuario_tem_permissao_clinica
from apps.profissionais.access import obter_profissional_ativo
from apps.prontuarios.access import dentista_tem_vinculo_assistencial

from apps.documentacao_clinica.models import (
    ArquivoClinico,
    HistoricoArquivoClinico,
)


def validar_usuario(usuario):
    if (
        not usuario
        or not getattr(usuario, "is_authenticated", False)
        or not getattr(usuario, "is_active", False)
    ):
        raise ValidationError(
            "É necessário um usuário autenticado e ativo."
        )


def obter_usuario_com_permissao(*, usuario, operacao):
    validar_usuario(usuario)

    Usuario = get_user_model()

    try:
        usuario_atual = Usuario.objects.get(
            pk=usuario.pk,
            is_active=True,
        )
    except (Usuario.DoesNotExist, AttributeError):
        raise PermissionDenied(
            "Usuário inativo ou sem autorização para esta operação."
        )

    if not usuario_tem_permissao_clinica(
        usuario_atual,
        "documentacao_clinica",
        "arquivoclinico",
        operacao,
    ):
        raise PermissionDenied(
            "Você não possui autorização para esta operação."
        )

    return usuario_atual


def validar_escopo_arquivo_clinico(*, arquivo, usuario):
    """
    Garante que o usuário tenha acesso ao paciente também na camada
    de serviços, independentemente da validação feita pela API.
    """
    if usuario.tipo == "ADMIN":
        return

    if usuario.tipo != "DENTISTA":
        raise PermissionDenied(
            "Este usuário não pode operar arquivos clínicos."
        )

    profissional = obter_profissional_ativo(usuario)

    if not profissional:
        raise PermissionDenied(
            "O dentista não possui cadastro profissional ativo."
        )

    possui_vinculo = dentista_tem_vinculo_assistencial(
        prontuario_id=arquivo.prontuario_id,
        profissional=profissional,
    )

    if not possui_vinculo:
        raise PermissionDenied(
            "O dentista não possui vínculo com o paciente deste arquivo."
        )


@transaction.atomic
def registrar_historico(
    *,
    arquivo,
    usuario,
    tipo_evento,
    descricao,
    dados=None,
):
    validar_usuario(usuario)

    if not isinstance(arquivo, ArquivoClinico):
        raise ValidationError("Arquivo clínico inválido.")

    if tipo_evento not in HistoricoArquivoClinico.TipoEvento.values:
        raise ValidationError({"tipo_evento": "Evento inválido."})

    if not descricao or not descricao.strip():
        raise ValidationError({"descricao": "Informe a descrição do evento."})

    return HistoricoArquivoClinico.objects.create(
        arquivo=arquivo,
        usuario=usuario,
        tipo_evento=tipo_evento,
        descricao=descricao.strip(),
        dados=dados or {},
    )


@transaction.atomic
def excluir_arquivo_clinico(*, arquivo_id, usuario, descricao=""):
    usuario = obter_usuario_com_permissao(
        usuario=usuario,
        operacao="excluir",
    )

    arquivo = (
        ArquivoClinico.objects
        .select_for_update()
        .get(pk=arquivo_id)
    )

    validar_escopo_arquivo_clinico(
        arquivo=arquivo,
        usuario=usuario,
    )

    if (
        arquivo.status != ArquivoClinico.Status.ATIVO
        or arquivo.excluido_em is not None
    ):
        raise ValidationError(
            "Somente arquivos ativos podem ser excluídos."
        )

    momento = timezone.now()

    arquivo.status = ArquivoClinico.Status.EXCLUIDO
    arquivo.excluido_em = momento
    arquivo.excluido_por = usuario
    arquivo.save(
        update_fields=[
            "status",
            "excluido_em",
            "excluido_por",
            "atualizado_em",
        ]
    )

    registrar_historico(
        arquivo=arquivo,
        usuario=usuario,
        tipo_evento=HistoricoArquivoClinico.TipoEvento.EXCLUSAO,
        descricao=(
            descricao.strip()
            if descricao and descricao.strip()
            else "Arquivo clínico excluído logicamente."
        ),
        dados={
            "status_anterior": ArquivoClinico.Status.ATIVO,
            "status_novo": ArquivoClinico.Status.EXCLUIDO,
        },
    )

    return arquivo


@transaction.atomic
def restaurar_arquivo_clinico(*, arquivo_id, usuario, descricao=""):
    usuario = obter_usuario_com_permissao(
        usuario=usuario,
        operacao="restaurar",
    )

    arquivo = (
        ArquivoClinico.objects
        .select_for_update()
        .get(pk=arquivo_id)
    )

    validar_escopo_arquivo_clinico(
        arquivo=arquivo,
        usuario=usuario,
    )

    if (
        arquivo.status != ArquivoClinico.Status.EXCLUIDO
        or arquivo.excluido_em is None
    ):
        raise ValidationError(
            "Somente arquivos excluídos logicamente podem ser restaurados."
        )

    arquivo.status = ArquivoClinico.Status.ATIVO
    arquivo.excluido_em = None
    arquivo.excluido_por = None
    arquivo.save(
        update_fields=[
            "status",
            "excluido_em",
            "excluido_por",
            "atualizado_em",
        ]
    )

    registrar_historico(
        arquivo=arquivo,
        usuario=usuario,
        tipo_evento=HistoricoArquivoClinico.TipoEvento.RESTAURACAO,
        descricao=(
            descricao.strip()
            if descricao and descricao.strip()
            else "Arquivo clínico restaurado."
        ),
        dados={
            "status_anterior": ArquivoClinico.Status.EXCLUIDO,
            "status_novo": ArquivoClinico.Status.ATIVO,
        },
    )

    return arquivo
