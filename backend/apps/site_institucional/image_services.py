import re

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.site_institucional.models import (
    ConteudoInstitucional,
    HistoricoImagemInstitucional,
    ImagemInstitucional,
    VersaoConteudoInstitucional,
    VersaoImagemInstitucional,
    VinculoImagemConteudo,
    _permitir_gravacao_imagem,
)
from apps.site_institucional.services import (
    _validar_usuario,
)


APP_LABEL = "site_institucional"
MODELO_IMAGEM = "imageminstitucional"
MODELO_HISTORICO_IMAGEM = "historicoimageminstitucional"
MODELO_CONTEUDO = "conteudoinstitucional"

MIMES_IMAGEM_PERMITIDOS = {
    "image/jpeg",
    "image/png",
    "image/webp",
}

PADRAO_CHECKSUM = re.compile(r"^[a-fA-F0-9]{64}$")


def _validar_texto(valor, campo, limite, obrigatorio=True):
    if not isinstance(valor, str):
        raise ValidationError({campo: "Informe um texto válido."})

    valor = valor.strip()

    if obrigatorio and not valor:
        raise ValidationError({campo: "Este campo é obrigatório."})

    if len(valor) > limite:
        raise ValidationError({
            campo: f"O limite deste campo é {limite} caracteres."
        })

    return valor


def _validar_metadados_arquivo(
    *,
    storage_key,
    nome_arquivo,
    mime_type,
    tamanho_bytes,
    largura,
    altura,
    checksum_sha256,
):
    storage_key = _validar_texto(
        storage_key, "storage_key", 180
    )

    if (
        "/" in storage_key
        or "\\" in storage_key
        or ".." in storage_key
    ):
        raise ValidationError({
            "storage_key": "Identificador de armazenamento inválido."
        })

    nome_arquivo = _validar_texto(
        nome_arquivo, "nome_arquivo", 255
    )

    if mime_type not in MIMES_IMAGEM_PERMITIDOS:
        raise ValidationError({
            "mime_type": "Formato de imagem não permitido."
        })

    if (
        isinstance(tamanho_bytes, bool)
        or not isinstance(tamanho_bytes, int)
        or tamanho_bytes <= 0
        or tamanho_bytes > settings.INSTITUTIONAL_IMAGE_MAX_BYTES
    ):
        raise ValidationError({
            "tamanho_bytes": "O arquivo excede o limite configurado."
        })

    for campo, valor in (
        ("largura", largura),
        ("altura", altura),
    ):
        if (
            isinstance(valor, bool)
            or not isinstance(valor, int)
            or valor <= 0
        ):
            raise ValidationError({
                campo: "Dimensão de imagem inválida ou excessiva."
            })

    if largura * altura > settings.INSTITUTIONAL_IMAGE_MAX_PIXELS:
        raise ValidationError({
            "largura": "Dimensão total da imagem excede o limite configurado.",
            "altura": "Dimensão total da imagem excede o limite configurado.",
        })

    if (
        not isinstance(checksum_sha256, str)
        or not PADRAO_CHECKSUM.fullmatch(checksum_sha256)
    ):
        raise ValidationError({
            "checksum_sha256": "Checksum SHA-256 inválido."
        })

    return {
        "storage_key": storage_key,
        "nome_arquivo": nome_arquivo,
        "mime_type": mime_type,
        "tamanho_bytes": tamanho_bytes,
        "largura": largura,
        "altura": altura,
        "checksum_sha256": checksum_sha256.lower(),
    }


def _obter_imagem_bloqueada(imagem_id):
    try:
        return (
            ImagemInstitucional.objects
            .select_for_update()
            .get(pk=imagem_id)
        )
    except (
        ImagemInstitucional.DoesNotExist,
        TypeError,
        ValueError,
    ):
        raise ValidationError("Imagem institucional não encontrada.")


def _obter_versao_bloqueada(imagem, versao_id):
    try:
        return (
            VersaoImagemInstitucional.objects
            .select_for_update()
            .get(pk=versao_id, imagem=imagem)
        )
    except (
        VersaoImagemInstitucional.DoesNotExist,
        TypeError,
        ValueError,
    ):
        raise ValidationError(
            "A versão informada não pertence a esta imagem."
        )


def _snapshot_imagem(imagem):
    versao = imagem.versao_atual

    return {
        "id": str(imagem.pk),
        "titulo": imagem.titulo,
        "descricao": imagem.descricao,
        "status": imagem.status,
        "versao_atual": versao.numero if versao else None,
        "storage_key": versao.storage_key if versao else None,
        "nome_arquivo": versao.nome_arquivo if versao else None,
        "mime_type": versao.mime_type if versao else None,
        "tamanho_bytes": versao.tamanho_bytes if versao else None,
        "largura": versao.largura if versao else None,
        "altura": versao.altura if versao else None,
        "checksum_sha256": (
            versao.checksum_sha256 if versao else None
        ),
    }


def _registrar_historico(
    *,
    imagem,
    usuario,
    tipo_evento,
    descricao,
    versao=None,
    dados_anteriores=None,
    dados_novos=None,
):
    registro = HistoricoImagemInstitucional(
        imagem=imagem,
        versao=versao,
        usuario=usuario,
        tipo_evento=tipo_evento,
        descricao=descricao,
        dados_anteriores=dados_anteriores,
        dados_novos=dados_novos or {},
    )
    registro.full_clean()
    registro.save()
    return registro


def criar_imagem(
    *,
    usuario,
    titulo,
    descricao="",
    storage_key,
    nome_arquivo,
    mime_type,
    tamanho_bytes,
    largura,
    altura,
    checksum_sha256,
):
    """Cria a identidade da imagem e sua primeira versão imutável."""
    titulo = _validar_texto(titulo, "titulo", 180)
    descricao = _validar_texto(
        descricao, "descricao", 10000, obrigatorio=False
    )
    metadados = _validar_metadados_arquivo(
        storage_key=storage_key,
        nome_arquivo=nome_arquivo,
        mime_type=mime_type,
        tamanho_bytes=tamanho_bytes,
        largura=largura,
        altura=altura,
        checksum_sha256=checksum_sha256,
    )

    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            modelo=MODELO_IMAGEM,
            operacao="add",
        )

        imagem = ImagemInstitucional(
            titulo=titulo,
            descricao=descricao,
            status=ImagemInstitucional.Status.ATIVA,
            criado_por=usuario_atual,
            atualizado_por=usuario_atual,
        )
        imagem.full_clean()

        with _permitir_gravacao_imagem():
            imagem.save()

            versao = VersaoImagemInstitucional(
                imagem=imagem,
                numero=1,
                criado_por=usuario_atual,
                **metadados,
            )
            versao.full_clean()
            versao.save()

            imagem.versao_atual = versao
            imagem.full_clean()
            imagem.save()

            _registrar_historico(
                imagem=imagem,
                versao=versao,
                usuario=usuario_atual,
                tipo_evento=HistoricoImagemInstitucional.TipoEvento.ENVIO,
                descricao="Imagem adicionada à biblioteca.",
                dados_novos=_snapshot_imagem(imagem),
            )

        return imagem


def substituir_imagem(
    *,
    imagem_id,
    usuario,
    storage_key,
    nome_arquivo,
    mime_type,
    tamanho_bytes,
    largura,
    altura,
    checksum_sha256,
):
    """Cria nova versão sem alterar ou remover arquivos anteriores."""
    metadados = _validar_metadados_arquivo(
        storage_key=storage_key,
        nome_arquivo=nome_arquivo,
        mime_type=mime_type,
        tamanho_bytes=tamanho_bytes,
        largura=largura,
        altura=altura,
        checksum_sha256=checksum_sha256,
    )

    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            modelo=MODELO_IMAGEM,
            operacao="change",
        )
        imagem = _obter_imagem_bloqueada(imagem_id)

        if imagem.status != ImagemInstitucional.Status.ATIVA:
            raise ValidationError(
                "Não é possível substituir uma imagem arquivada."
            )

        anterior = _snapshot_imagem(imagem)
        ultima = (
            VersaoImagemInstitucional.objects
            .filter(imagem=imagem)
            .order_by("-numero")
            .first()
        )
        proximo_numero = (ultima.numero if ultima else 0) + 1

        with _permitir_gravacao_imagem():
            versao = VersaoImagemInstitucional(
                imagem=imagem,
                numero=proximo_numero,
                criado_por=usuario_atual,
                **metadados,
            )
            versao.full_clean()
            versao.save()

            imagem.versao_atual = versao
            imagem.atualizado_por = usuario_atual
            imagem.full_clean()
            imagem.save()

            _registrar_historico(
                imagem=imagem,
                versao=versao,
                usuario=usuario_atual,
                tipo_evento=(
                    HistoricoImagemInstitucional.TipoEvento.SUBSTITUICAO
                ),
                descricao=f"Imagem substituída pela versão {versao.numero}.",
                dados_anteriores=anterior,
                dados_novos=_snapshot_imagem(imagem),
            )

        return imagem


def arquivar_imagem(*, imagem_id, usuario):
    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            codename="arquivar_imageminstitucional",
            modelo_codename=MODELO_IMAGEM,
        )
        imagem = _obter_imagem_bloqueada(imagem_id)

        if imagem.status == ImagemInstitucional.Status.ARQUIVADA:
            raise ValidationError("Esta imagem já está arquivada.")

        anterior = _snapshot_imagem(imagem)
        imagem.status = ImagemInstitucional.Status.ARQUIVADA
        imagem.atualizado_por = usuario_atual

        with _permitir_gravacao_imagem():
            imagem.full_clean()
            imagem.save()

            _registrar_historico(
                imagem=imagem,
                versao=imagem.versao_atual,
                usuario=usuario_atual,
                tipo_evento=(
                    HistoricoImagemInstitucional.TipoEvento.ARQUIVAMENTO
                ),
                descricao="Imagem arquivada.",
                dados_anteriores=anterior,
                dados_novos=_snapshot_imagem(imagem),
            )

        return imagem


def restaurar_imagem(*, imagem_id, usuario):
    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            codename="arquivar_imageminstitucional",
            modelo_codename=MODELO_IMAGEM,
        )
        imagem = _obter_imagem_bloqueada(imagem_id)

        if imagem.status != ImagemInstitucional.Status.ARQUIVADA:
            raise ValidationError("Esta imagem não está arquivada.")

        anterior = _snapshot_imagem(imagem)
        imagem.status = ImagemInstitucional.Status.ATIVA
        imagem.atualizado_por = usuario_atual

        with _permitir_gravacao_imagem():
            imagem.full_clean()
            imagem.save()

            _registrar_historico(
                imagem=imagem,
                versao=imagem.versao_atual,
                usuario=usuario_atual,
                tipo_evento=(
                    HistoricoImagemInstitucional.TipoEvento.RESTAURACAO
                ),
                descricao="Imagem restaurada à biblioteca.",
                dados_anteriores=anterior,
                dados_novos=_snapshot_imagem(imagem),
            )

        return imagem


def obter_imagem(*, imagem_id, usuario):
    with transaction.atomic():
        _validar_usuario(
            usuario,
            modelo=MODELO_IMAGEM,
            operacao="view",
        )
    return (
        ImagemInstitucional.objects
        .select_related("versao_atual", "criado_por", "atualizado_por")
        .get(pk=imagem_id)
    )


def listar_imagens(*, usuario, status=None):
    with transaction.atomic():
        _validar_usuario(
            usuario,
            modelo=MODELO_IMAGEM,
            operacao="view",
        )

    filtros = {}
    if status is not None:
        status_validos = {
            escolha for escolha, _ in ImagemInstitucional.Status.choices
        }
        if status not in status_validos:
            raise ValidationError({"status": "Situação inválida."})
        filtros["status"] = status

    return (
        ImagemInstitucional.objects
        .filter(**filtros)
        .select_related("versao_atual", "criado_por", "atualizado_por")
    )


def obter_historico_imagem(*, imagem_id, usuario):
    with transaction.atomic():
        _validar_usuario(
            usuario,
            modelo=MODELO_HISTORICO_IMAGEM,
            operacao="view",
        )
    imagem = ImagemInstitucional.objects.filter(pk=imagem_id).first()

    if imagem is None:
        raise ValidationError("Imagem institucional não encontrada.")

    return (
        HistoricoImagemInstitucional.objects
        .filter(imagem=imagem)
        .select_related("usuario", "versao")
    )


def vincular_imagem_a_versao_conteudo(
    *,
    versao_conteudo_id,
    versao_imagem_id,
    usuario,
    campo,
    posicao=0,
):
    """Vincula uma versão de imagem a um campo de uma versão em rascunho."""
    campo = _validar_texto(campo, "campo", 100)

    if (
        isinstance(posicao, bool)
        or not isinstance(posicao, int)
        or posicao < 0
    ):
        raise ValidationError({
            "posicao": "A posição deve ser um inteiro não negativo."
        })

    with transaction.atomic():
        usuario_atual = _validar_usuario(
            usuario,
            modelo=MODELO_CONTEUDO,
            operacao="change",
        )
        _validar_usuario(
            usuario_atual,
            modelo=MODELO_IMAGEM,
            operacao="view",
        )
        try:
            versao_conteudo = (
                VersaoConteudoInstitucional.objects
                .select_for_update()
                .select_related("conteudo")
                .get(pk=versao_conteudo_id)
            )
        except (
            VersaoConteudoInstitucional.DoesNotExist,
            TypeError,
            ValueError,
        ):
            raise ValidationError("Versão de conteúdo não encontrada.")

        if versao_conteudo.status != VersaoConteudoInstitucional.Status.RASCUNHO:
            raise ValidationError(
                "Imagens só podem ser vinculadas a versões em rascunho."
            )

        try:
            versao_imagem = (
                VersaoImagemInstitucional.objects
                .select_for_update()
                .select_related("imagem")
                .get(pk=versao_imagem_id)
            )
        except (
            VersaoImagemInstitucional.DoesNotExist,
            TypeError,
            ValueError,
        ):
            raise ValidationError("Versão de imagem não encontrada.")

        imagem = (
            ImagemInstitucional.objects
            .select_for_update()
            .get(pk=versao_imagem.imagem_id)
        )

        if imagem.status != ImagemInstitucional.Status.ATIVA:
            raise ValidationError(
                "Não é possível vincular uma imagem arquivada."
            )

        vinculo = VinculoImagemConteudo(
            versao_conteudo=versao_conteudo,
            versao_imagem=versao_imagem,
            campo=campo,
            posicao=posicao,
        )
        vinculo.full_clean()

        with _permitir_gravacao_imagem():
            vinculo.save()

        return vinculo


def listar_imagens_da_versao_conteudo(
    *,
    versao_conteudo_id,
    usuario,
):
    with transaction.atomic():
        _validar_usuario(
            usuario,
            modelo=MODELO_CONTEUDO,
            operacao="view",
        )

    return (
        VinculoImagemConteudo.objects
        .filter(versao_conteudo_id=versao_conteudo_id)
        .select_related(
            "versao_imagem",
            "versao_imagem__imagem",
        )
        .order_by("campo", "posicao", "pk")
    )


def validar_imagens_para_publicacao(*, versao_conteudo):
    """
    Confirma que todas as imagens vinculadas à versão podem ser publicadas.

    A imagem é bloqueada durante a validação para impedir arquivamento
    concorrente enquanto a publicação está sendo preparada.
    """
    from apps.site_institucional import image_storage_backend

    vinculos = (
        VinculoImagemConteudo.objects
        .filter(versao_conteudo=versao_conteudo)
        .select_related("versao_imagem")
        .order_by("campo", "posicao", "pk")
    )

    for vinculo in vinculos:
        imagem = (
            ImagemInstitucional.objects
            .select_for_update()
            .get(pk=vinculo.versao_imagem.imagem_id)
        )

        if imagem.status != ImagemInstitucional.Status.ATIVA:
            raise ValidationError(
                "A publicação foi impedida: uma imagem vinculada está arquivada."
            )

        if not image_storage_backend.arquivo_existe(
            vinculo.versao_imagem.storage_key
        ):
            raise ValidationError(
                "A publicação foi impedida: um arquivo de imagem vinculado "
                "não foi encontrado no armazenamento."
            )


def copiar_vinculos_para_nova_versao(
    *,
    versao_origem,
    nova_versao,
    validar_armazenamento=True,
):
    """
    Copia os vínculos imutáveis para uma nova versão em rascunho.

    As versões físicas das imagens não são duplicadas nem alteradas.
    """
    from apps.site_institucional import image_storage_backend

    vinculos_origem = list(
        VinculoImagemConteudo.objects
        .filter(versao_conteudo=versao_origem)
        .select_related("versao_imagem")
        .order_by("campo", "posicao", "pk")
    )

    imagens_bloqueadas = {}

    for vinculo in vinculos_origem:
        imagem_id = vinculo.versao_imagem.imagem_id

        if imagem_id not in imagens_bloqueadas:
            imagens_bloqueadas[imagem_id] = (
                ImagemInstitucional.objects
                .select_for_update()
                .get(pk=imagem_id)
            )

        imagem = imagens_bloqueadas[imagem_id]

        if validar_armazenamento:
            if imagem.status != ImagemInstitucional.Status.ATIVA:
                raise ValidationError(
                    "Não é possível restaurar a versão: uma imagem vinculada "
                    "está arquivada. Restaure a imagem antes de continuar."
                )

            if not image_storage_backend.arquivo_existe(
                vinculo.versao_imagem.storage_key
            ):
                raise ValidationError(
                    "Não é possível restaurar a versão: um arquivo de imagem "
                    "vinculado não foi encontrado no armazenamento."
                )

    criados = []

    with _permitir_gravacao_imagem():
        for vinculo in vinculos_origem:
            novo_vinculo = VinculoImagemConteudo(
                versao_conteudo=nova_versao,
                versao_imagem=vinculo.versao_imagem,
                campo=vinculo.campo,
                posicao=vinculo.posicao,
            )
            novo_vinculo.full_clean()
            novo_vinculo.save()
            criados.append(novo_vinculo)

    return criados
