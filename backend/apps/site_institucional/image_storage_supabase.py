import io

from django.conf import settings
from django.core.exceptions import ValidationError

from apps.site_institucional.image_storage import _validar_storage_key


class ErroUploadImagemInstitucional(ValidationError):
    """Falha de upload que pode ter deixado objeto remoto persistido."""

    def __init__(self, mensagem, *, objeto_pode_existir=False):
        super().__init__(mensagem)
        self.objeto_pode_existir = objeto_pode_existir


def _obter_bucket():
    url = getattr(settings, "SUPABASE_URL", "")
    chave = getattr(settings, "SUPABASE_SECRET_KEY", "")
    nome_bucket = getattr(
        settings,
        "INSTITUTIONAL_IMAGE_STORAGE_BUCKET",
        "imagens-institucionais",
    )

    if not url or not chave or not nome_bucket:
        raise ValidationError(
            "O armazenamento remoto de imagens não está configurado."
        )

    try:
        from supabase import create_client
        from supabase.lib.client_options import SyncClientOptions

        opcoes = SyncClientOptions(
            headers={"Authorization": ""},
            auto_refresh_token=False,
            persist_session=False,
        )

        cliente = create_client(url, chave, options=opcoes)
        cliente.options.headers.pop("Authorization", None)

        return cliente.storage.from_(nome_bucket)

    except Exception as exc:
        raise ValidationError(
            "Não foi possível inicializar o armazenamento remoto de imagens."
        ) from exc


def _status_erro(exc):
    return str(
        getattr(exc, "status", getattr(exc, "status_code", ""))
    )


def _erro_duplicidade(exc):
    codigo = str(getattr(exc, "code", "")).lower()
    mensagem = str(exc).lower()

    return (
        _status_erro(exc) == "409"
        or "duplicate" in codigo
        or "resourcealreadyexists" in codigo
        or "already exists" in mensagem
    )


def salvar_arquivo(storage_key, conteudo, content_type):
    storage_key = _validar_storage_key(storage_key)

    if not isinstance(conteudo, (bytes, bytearray, memoryview)):
        raise ValidationError("Conteúdo de imagem inválido.")

    conteudo = bytes(conteudo)

    if not conteudo:
        raise ValidationError("Não é permitido salvar imagem vazia.")

    if len(conteudo) > settings.INSTITUTIONAL_IMAGE_MAX_BYTES:
        raise ValidationError("Imagem excede o limite permitido.")

    if content_type not in {
        "image/jpeg",
        "image/png",
        "image/webp",
    }:
        raise ValidationError("Tipo de imagem não permitido.")

    bucket = _obter_bucket()
    tentativa_upload_iniciada = False

    try:
        tentativa_upload_iniciada = True

        bucket.upload(
            storage_key,
            conteudo,
            file_options={
                "content-type": content_type,
                "upsert": "false",
            },
        )

        return storage_key

    except Exception as exc:
        if _erro_duplicidade(exc):
            raise ErroUploadImagemInstitucional(
                "Já existe uma imagem com esse identificador.",
                objeto_pode_existir=False,
            ) from exc

        raise ErroUploadImagemInstitucional(
            "Não foi possível salvar a imagem institucional.",
            objeto_pode_existir=tentativa_upload_iniciada,
        ) from exc


def abrir_arquivo(storage_key):
    storage_key = _validar_storage_key(storage_key)

    try:
        dados = _obter_bucket().download(storage_key)
        return io.BytesIO(dados)

    except Exception as exc:
        if _status_erro(exc) == "404":
            raise FileNotFoundError(storage_key) from exc

        raise ValidationError(
            "Não foi possível abrir a imagem institucional."
        ) from exc


def arquivo_existe(storage_key):
    storage_key = _validar_storage_key(storage_key)

    try:
        _obter_bucket().info(storage_key)
        return True

    except Exception as exc:
        if _status_erro(exc) == "404":
            return False

        raise ValidationError(
            "Não foi possível consultar a imagem institucional."
        ) from exc


def excluir_arquivo_fisico(storage_key):
    storage_key = _validar_storage_key(storage_key)

    try:
        _obter_bucket().remove([storage_key])
        return True

    except Exception as exc:
        raise ValidationError(
            "Não foi possível excluir fisicamente a imagem institucional."
        ) from exc
