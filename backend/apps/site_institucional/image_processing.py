import hashlib
import warnings
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError
from django.conf import settings
from django.core.exceptions import ValidationError


FORMATOS_PERMITIDOS = {
    "JPEG": ("image/jpeg", ".jpg"),
    "PNG": ("image/png", ".png"),
    "WEBP": ("image/webp", ".webp"),
}


def processar_imagem_institucional(conteudo):
    """
    Valida e reprocessa uma imagem institucional.

    Retorna os bytes normalizados e seus metadados.
    Não grava arquivos nem cria registros no banco.
    """
    if not isinstance(conteudo, (bytes, bytearray, memoryview)):
        raise ValidationError("O conteúdo enviado não é válido.")

    conteudo = bytes(conteudo)
    limite_bytes = settings.INSTITUTIONAL_IMAGE_MAX_BYTES
    limite_pixels = settings.INSTITUTIONAL_IMAGE_MAX_PIXELS

    if not conteudo:
        raise ValidationError("O arquivo enviado está vazio.")

    if len(conteudo) > limite_bytes:
        raise ValidationError("A imagem original excede o limite configurado.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)

            # Primeira abertura: identificar formato e verificar integridade.
            with Image.open(BytesIO(conteudo)) as original:
                formato = original.format

                if formato not in FORMATOS_PERMITIDOS:
                    raise ValidationError(
                        "Formato não permitido. Envie JPEG, PNG ou WEBP."
                    )

                if getattr(original, "is_animated", False):
                    raise ValidationError(
                        "Imagens animadas não são permitidas."
                    )

                if getattr(original, "n_frames", 1) != 1:
                    raise ValidationError(
                        "Imagens com múltiplos quadros não são permitidas."
                    )

                largura, altura = original.size

                if (
                    largura <= 0
                    or altura <= 0
                    or largura * altura > limite_pixels
                ):
                    raise ValidationError(
                        "As dimensões da imagem excedem o limite permitido."
                    )

                original.verify()

            # Segunda abertura: decodificar e normalizar a imagem.
            with Image.open(BytesIO(conteudo)) as original:
                original.load()

                imagem = ImageOps.exif_transpose(original)

                # Cria uma imagem nova, sem EXIF, comentários ou metadados
                # herdados do arquivo original.
                possui_alpha = (
                    "A" in imagem.getbands()
                    or "transparency" in imagem.info
                )

                if formato == "JPEG":
                    imagem_normalizada = imagem.convert("RGB")
                elif possui_alpha:
                    imagem_normalizada = imagem.convert("RGBA")
                else:
                    imagem_normalizada = imagem.convert("RGB")

                largura_final, altura_final = imagem_normalizada.size

                if (
                    largura_final <= 0
                    or altura_final <= 0
                    or largura_final * altura_final > limite_pixels
                ):
                    raise ValidationError(
                        "As dimensões normalizadas excedem o limite."
                    )

                saida = BytesIO()

                if formato == "JPEG":
                    imagem_normalizada.save(
                        saida,
                        format="JPEG",
                        quality=88,
                        optimize=True,
                        progressive=True,
                    )
                elif formato == "PNG":
                    imagem_normalizada.save(
                        saida,
                        format="PNG",
                        optimize=True,
                        compress_level=9,
                    )
                else:
                    imagem_normalizada.save(
                        saida,
                        format="WEBP",
                        quality=88,
                        method=6,
                    )

                imagem_normalizada.close()

        conteudo_final = saida.getvalue()

    except ValidationError:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        ValueError,
        SyntaxError,
    ):
        raise ValidationError(
            "Não foi possível validar ou processar a imagem enviada."
        )

    if not conteudo_final:
        raise ValidationError("O processamento gerou um arquivo vazio.")

    if len(conteudo_final) > limite_bytes:
        raise ValidationError(
            "A imagem reprocessada excede o limite configurado."
        )

    mime_type, extensao = FORMATOS_PERMITIDOS[formato]

    return {
        "conteudo": conteudo_final,
        "formato": formato,
        "mime_type": mime_type,
        "extensao": extensao,
        "tamanho_bytes": len(conteudo_final),
        "largura": largura_final,
        "altura": altura_final,
        "checksum_sha256": hashlib.sha256(conteudo_final).hexdigest(),
    }
