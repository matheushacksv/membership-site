import io

from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

# Evita bomba de descompressão (imagem minúscula em bytes, gigante em pixels).
Image.MAX_IMAGE_PIXELS = 60_000_000

INVALID_IMAGE_MSG = 'Não foi possível ler a imagem. Envie um arquivo jpg, png ou webp válido.'


def to_webp(file, *, max_width: int, quality: int = 82) -> ContentFile:
    """Converte uma imagem enviada em WebP, reduzindo (proporcional) se passar de max_width.

    Levanta ValueError com mensagem PT-BR se o Pillow não conseguir abrir o arquivo.
    """
    try:
        img = Image.open(file)
        img.load()
        img = ImageOps.exif_transpose(img)
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ValueError(INVALID_IMAGE_MSG) from None

    has_alpha = img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info)
    img = img.convert('RGBA' if has_alpha else 'RGB')

    if img.width > max_width:
        height = max(1, round(img.height * max_width / img.width))
        img = img.resize((max_width, height), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format='WEBP', quality=quality, method=6)
    return ContentFile(buf.getvalue())
