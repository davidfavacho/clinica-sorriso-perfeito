import os
import re
import stat
import tempfile
import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError


_PADRAO_STORAGE_KEY = re.compile(
    r"^[a-f0-9]{32}\.(?:jpg|png|webp)$"
)


def gerar_storage_key(extensao):
    extensoes = {".jpg", ".png", ".webp"}

    if not isinstance(extensao, str):
        raise ValidationError("Extensão de imagem inválida.")

    extensao = extensao.lower()
    if not extensao.startswith("."):
        extensao = "." + extensao

    if extensao not in extensoes:
        raise ValidationError("Extensão de imagem não permitida.")

    return f"{uuid.uuid4().hex}{extensao}"


def _validar_storage_key(storage_key):
    if (
        not isinstance(storage_key, str)
        or not _PADRAO_STORAGE_KEY.fullmatch(storage_key)
    ):
        raise ValidationError("Identificador de armazenamento inválido.")

    return storage_key


def _obter_diretorio():
    diretorio = Path(
        settings.INSTITUTIONAL_IMAGE_STORAGE_ROOT
    ).expanduser()

    try:
        diretorio.mkdir(mode=0o700, parents=True, exist_ok=True)

        informacoes = diretorio.lstat()

        if not stat.S_ISDIR(informacoes.st_mode):
            raise ValidationError(
                "O armazenamento institucional não é um diretório regular."
            )

        if stat.S_ISLNK(informacoes.st_mode):
            raise ValidationError(
                "Links simbólicos não são permitidos no armazenamento."
            )

        os.chmod(diretorio, 0o700)

    except ValidationError:
        raise
    except OSError:
        raise ValidationError(
            "Não foi possível preparar o armazenamento institucional."
        )

    return diretorio


def salvar_arquivo(storage_key, conteudo):
    storage_key = _validar_storage_key(storage_key)

    if not isinstance(conteudo, (bytes, bytearray, memoryview)):
        raise ValidationError("Conteúdo de arquivo inválido.")

    conteudo = bytes(conteudo)

    if not conteudo:
        raise ValidationError("Não é permitido salvar arquivo vazio.")

    if len(conteudo) > settings.INSTITUTIONAL_IMAGE_MAX_BYTES:
        raise ValidationError("Arquivo excede o limite permitido.")

    diretorio = _obter_diretorio()
    destino = diretorio / storage_key
    temporario = None

    try:
        descritor, caminho_temporario = tempfile.mkstemp(
            prefix=".upload-",
            dir=str(diretorio),
        )
        temporario = Path(caminho_temporario)

        os.fchmod(descritor, 0o600)

        with os.fdopen(descritor, "wb") as arquivo:
            arquivo.write(conteudo)
            arquivo.flush()
            os.fsync(arquivo.fileno())

        # Criação atômica e sem sobrescrita do destino.
        os.link(
            temporario,
            destino,
            follow_symlinks=False,
        )

        temporario.unlink()
        temporario = None

        # Persistir a entrada do diretório quando suportado.
        try:
            descritor_diretorio = os.open(
                diretorio,
                os.O_RDONLY,
            )
            try:
                os.fsync(descritor_diretorio)
            finally:
                os.close(descritor_diretorio)
        except OSError:
            pass

        return storage_key

    except FileExistsError:
        raise ValidationError(
            "Já existe um arquivo com esse identificador."
        )
    except ValidationError:
        raise
    except OSError:
        raise ValidationError(
            "Não foi possível salvar a imagem institucional."
        )
    finally:
        if temporario is not None:
            try:
                temporario.unlink(missing_ok=True)
            except OSError:
                pass


def abrir_arquivo(storage_key):
    storage_key = _validar_storage_key(storage_key)
    caminho = _obter_diretorio() / storage_key

    try:
        descritor = os.open(
            caminho,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
        )

        informacoes = os.fstat(descritor)

        if not stat.S_ISREG(informacoes.st_mode):
            os.close(descritor)
            raise ValidationError("O arquivo armazenado não é regular.")

        return os.fdopen(descritor, "rb")

    except ValidationError:
        raise
    except FileNotFoundError:
        raise ValidationError("Imagem institucional não encontrada.")
    except OSError:
        raise ValidationError(
            "Não foi possível abrir a imagem institucional."
        )


def arquivo_existe(storage_key):
    storage_key = _validar_storage_key(storage_key)
    caminho = _obter_diretorio() / storage_key

    try:
        informacoes = caminho.lstat()
    except FileNotFoundError:
        return False
    except OSError:
        raise ValidationError(
            "Não foi possível consultar o armazenamento institucional."
        )

    return stat.S_ISREG(informacoes.st_mode)


def excluir_arquivo_fisico(storage_key):
    storage_key = _validar_storage_key(storage_key)
    caminho = _obter_diretorio() / storage_key

    try:
        informacoes = caminho.lstat()

        if not stat.S_ISREG(informacoes.st_mode):
            raise ValidationError(
                "Somente arquivos regulares podem ser removidos."
            )

        caminho.unlink()
        return True

    except FileNotFoundError:
        return False
    except ValidationError:
        raise
    except OSError:
        raise ValidationError(
            "Não foi possível excluir a imagem institucional."
        )
