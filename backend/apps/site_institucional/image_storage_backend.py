from django.conf import settings
from django.core.exceptions import ValidationError

from apps.site_institucional import image_storage


def _obter_backend():
    backend = getattr(
        settings,
        "INSTITUTIONAL_IMAGE_STORAGE_BACKEND",
        "local",
    )

    if backend not in {"local", "supabase"}:
        raise ValidationError(
            "Provedor de armazenamento institucional não reconhecido."
        )

    return backend


def gerar_storage_key(extensao):
    return image_storage.gerar_storage_key(extensao)


def salvar_arquivo(storage_key, conteudo, content_type=None):
    if _obter_backend() == "supabase":
        from apps.site_institucional import image_storage_supabase

        return image_storage_supabase.salvar_arquivo(
            storage_key,
            conteudo,
            content_type,
        )

    return image_storage.salvar_arquivo(storage_key, conteudo)


def abrir_arquivo(storage_key):
    if _obter_backend() == "supabase":
        from apps.site_institucional import image_storage_supabase

        return image_storage_supabase.abrir_arquivo(storage_key)

    return image_storage.abrir_arquivo(storage_key)


def arquivo_existe(storage_key):
    if _obter_backend() == "supabase":
        from apps.site_institucional import image_storage_supabase

        return image_storage_supabase.arquivo_existe(storage_key)

    return image_storage.arquivo_existe(storage_key)


def excluir_arquivo_fisico(storage_key):
    if _obter_backend() == "supabase":
        from apps.site_institucional import image_storage_supabase

        return image_storage_supabase.excluir_arquivo_fisico(storage_key)

    return image_storage.excluir_arquivo_fisico(storage_key)
