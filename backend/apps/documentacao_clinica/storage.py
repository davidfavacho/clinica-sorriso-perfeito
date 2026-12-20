"""
Armazenamento privado de arquivos clínicos.

O provedor local permanece como padrão. O Supabase é opcional,
privado e acessado exclusivamente pelo backend.
"""

import io
import os
import tempfile
from pathlib import Path

from django.conf import settings


class ErroArmazenamentoClinico(Exception):
    """Erro controlado nas operações de armazenamento clínico."""


class ErroUploadArmazenamentoClinico(ErroArmazenamentoClinico):
    """
    Erro durante upload remoto.

    objeto_pode_existir indica que a requisição chegou ao ponto de envio
    e o provedor pode ter armazenado o objeto apesar da falha de resposta.
    """

    def __init__(self, mensagem, *, objeto_pode_existir=False):
        super().__init__(mensagem)
        self.objeto_pode_existir = objeto_pode_existir


def _validar_storage_key(storage_key):
    if not isinstance(storage_key, str) or not storage_key:
        raise ErroArmazenamentoClinico("Chave de armazenamento inválida.")

    if (
        storage_key in {".", ".."}
        or "/" in storage_key
        or "\\" in storage_key
        or "\x00" in storage_key
        or len(storage_key) > 120
    ):
        raise ErroArmazenamentoClinico("Chave de armazenamento inválida.")

    return storage_key


def _obter_backend():
    backend = getattr(
        settings,
        "CLINICAL_FILE_STORAGE_BACKEND",
        "local",
    )

    if backend not in {"local", "supabase"}:
        raise ErroArmazenamentoClinico(
            "Provedor de armazenamento não reconhecido."
        )

    return backend


def _obter_bucket_supabase():
    url = getattr(settings, "SUPABASE_URL", "")
    chave = getattr(settings, "SUPABASE_SECRET_KEY", "")
    nome_bucket = getattr(
        settings,
        "SUPABASE_STORAGE_BUCKET",
        "arquivos-clinicos",
    )

    if not url or not chave or not nome_bucket:
        raise ErroArmazenamentoClinico(
            "O armazenamento Supabase não está configurado."
        )

    try:
        from supabase import create_client
        from supabase.lib.client_options import SyncClientOptions

        # A API key sb_secret_ deve ser enviada no cabeçalho apiKey,
        # nunca como token Bearer. O cabeçalho Authorization vazio
        # impede que o SDK tente recuperar uma sessão de usuário.
        opcoes = SyncClientOptions(
            headers={"Authorization": ""},
            auto_refresh_token=False,
            persist_session=False,
        )

        cliente = create_client(url, chave, options=opcoes)

        # O SDK mantém apiKey nos cabeçalhos e não precisamos de
        # Authorization para as operações administrativas do Storage.
        cliente.options.headers.pop("Authorization", None)

        return cliente.storage.from_(nome_bucket)
    except Exception as exc:
        raise ErroArmazenamentoClinico(
            "Não foi possível inicializar o armazenamento remoto."
        ) from exc


def _eh_nao_encontrado(exc):
    status = getattr(exc, "status", None)
    return str(status) == "404"


def _ler_arquivo_em_bytes(arquivo):
    if isinstance(arquivo, bytes):
        return arquivo

    posicao = None
    try:
        if hasattr(arquivo, "tell"):
            posicao = arquivo.tell()

        if hasattr(arquivo, "seek"):
            arquivo.seek(0)

        if hasattr(arquivo, "chunks"):
            return b"".join(arquivo.chunks())

        return arquivo.read()

    finally:
        if posicao is not None and hasattr(arquivo, "seek"):
            arquivo.seek(posicao)


def _obter_raiz():
    configuracao = os.environ.get("CLINICAL_FILE_STORAGE_ROOT")

    if configuracao:
        raiz = Path(configuracao).expanduser()
    else:
        raiz = (
            settings.BASE_DIR.parent.parent
            / "clinica-sorriso-perfeito-private"
        )

    if raiz.exists() and raiz.is_symlink():
        raise ErroArmazenamentoClinico(
            "O diretório privado não pode ser um link simbólico."
        )

    raiz.mkdir(mode=0o700, parents=True, exist_ok=True)

    if not raiz.is_dir():
        raise ErroArmazenamentoClinico(
            "O caminho configurado para armazenamento não é um diretório."
        )

    raiz = raiz.resolve()

    try:
        raiz.chmod(0o700)
    except OSError as exc:
        raise ErroArmazenamentoClinico(
            "Não foi possível proteger o diretório privado."
        ) from exc

    return raiz


def _obter_caminho(storage_key):
    _validar_storage_key(storage_key)

    raiz = _obter_raiz()
    caminho = raiz / storage_key

    if caminho.parent != raiz:
        raise ErroArmazenamentoClinico("Caminho de armazenamento inválido.")

    if caminho.is_symlink():
        raise ErroArmazenamentoClinico(
            "Links simbólicos não são aceitos no armazenamento."
        )

    return caminho


def salvar_arquivo(storage_key, arquivo, content_type=None):
    """
    Salva sem sobrescrever uma chave existente.
    No Supabase, utiliza upload privado sem upsert.
    """
    _validar_storage_key(storage_key)

    if _obter_backend() == "supabase":
        tentativa_upload_iniciada = False

        try:
            bucket = _obter_bucket_supabase()
            conteudo = _ler_arquivo_em_bytes(arquivo)

            # A partir daqui, uma falha de comunicação pode ser ambígua:
            # o provedor pode ter persistido o objeto antes da resposta.
            tentativa_upload_iniciada = True

            bucket.upload(
                storage_key,
                conteudo,
                file_options={
                    "content-type": content_type or "application/octet-stream",
                    "upsert": "false",
                },
            )
            return storage_key

        except ErroArmazenamentoClinico:
            raise
        except Exception as exc:
            codigo_erro = str(getattr(exc, "code", "")).lower()
            status_erro = str(getattr(exc, "status", ""))

            if (
                status_erro == "409"
                or "duplicate" in codigo_erro
                or "resourcealreadyexists" in codigo_erro
            ):
                raise ErroUploadArmazenamentoClinico(
                    "Já existe um arquivo com essa chave.",
                    objeto_pode_existir=False,
                ) from exc

            raise ErroUploadArmazenamentoClinico(
                "Não foi possível salvar o arquivo clínico.",
                objeto_pode_existir=tentativa_upload_iniciada,
            ) from exc

    destino = _obter_caminho(storage_key)
    temporario = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=".upload-",
            dir=destino.parent,
            delete=False,
        ) as saida:
            temporario = Path(saida.name)
            os.chmod(temporario, 0o600)

            if hasattr(arquivo, "chunks"):
                blocos = arquivo.chunks()
            else:
                def iterar_blocos():
                    while True:
                        bloco = arquivo.read(1024 * 1024)
                        if not bloco:
                            break
                        yield bloco
                blocos = iterar_blocos()

            for bloco in blocos:
                if bloco:
                    saida.write(bloco)

            saida.flush()
            os.fsync(saida.fileno())

        os.link(temporario, destino)
        temporario.unlink()
        temporario = None

        return storage_key

    except FileExistsError as exc:
        raise ErroArmazenamentoClinico(
            "Já existe um arquivo com essa chave."
        ) from exc
    except ErroArmazenamentoClinico:
        raise
    except OSError as exc:
        raise ErroArmazenamentoClinico(
            "Não foi possível salvar o arquivo clínico."
        ) from exc
    finally:
        if temporario is not None:
            try:
                temporario.unlink(missing_ok=True)
            except OSError:
                pass


def abrir_arquivo(storage_key):
    """Abre um arquivo para leitura binária."""
    _validar_storage_key(storage_key)

    if _obter_backend() == "supabase":
        try:
            dados = _obter_bucket_supabase().download(storage_key)
            return io.BytesIO(dados)
        except Exception as exc:
            if _eh_nao_encontrado(exc):
                raise FileNotFoundError(storage_key) from exc
            raise ErroArmazenamentoClinico(
                "Não foi possível abrir o arquivo clínico."
            ) from exc

    caminho = _obter_caminho(storage_key)

    try:
        descritor = os.open(
            caminho,
            os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0),
        )
        return os.fdopen(descritor, "rb")
    except FileNotFoundError:
        raise
    except OSError as exc:
        raise ErroArmazenamentoClinico(
            "Não foi possível abrir o arquivo clínico."
        ) from exc


def arquivo_existe(storage_key):
    """Verifica a existência do objeto no provedor selecionado."""
    _validar_storage_key(storage_key)

    if _obter_backend() == "supabase":
        try:
            _obter_bucket_supabase().info(storage_key)
            return True
        except Exception as exc:
            if _eh_nao_encontrado(exc):
                return False
            raise ErroArmazenamentoClinico(
                "Não foi possível verificar o arquivo clínico."
            ) from exc

    caminho = _obter_caminho(storage_key)
    return caminho.is_file() and not caminho.is_symlink()


def excluir_arquivo_fisico(storage_key):
    """
    Exclusão física explícita.
    Não deve ser chamada pela rotina de exclusão lógica clínica.
    """
    _validar_storage_key(storage_key)

    if _obter_backend() == "supabase":
        try:
            _obter_bucket_supabase().remove([storage_key])
            return
        except Exception as exc:
            raise ErroArmazenamentoClinico(
                "Não foi possível excluir fisicamente o arquivo."
            ) from exc

    caminho = _obter_caminho(storage_key)

    try:
        caminho.unlink(missing_ok=True)
    except OSError as exc:
        raise ErroArmazenamentoClinico(
            "Não foi possível excluir fisicamente o arquivo."
        ) from exc
