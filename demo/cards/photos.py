import hashlib
import io

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

from config.errors import RuleError

Image.MAX_IMAGE_PIXELS = 40_000_000
LENIENT_MAX_BYTES = 25 * 1024 * 1024


def prepare(upload):
    """Yüklenen dosyayı doğrular ve üst verisi temizlenmiş JPEG'e çevirir."""
    if not upload:
        raise RuleError("Başvuru için fotoğraf yüklemelisiniz.")
    lenient = settings.LENIENT_INPUT
    if upload.size > (LENIENT_MAX_BYTES if lenient else settings.PHOTO_MAX_BYTES):
        raise RuleError(f"Fotoğraf en fazla {25 if lenient else 5} MB olabilir.")
    try:
        image = Image.open(upload)
        if not lenient and image.format not in {"JPEG", "PNG"}:
            raise RuleError("Fotoğraf JPG veya PNG biçiminde olmalıdır.")
        image = ImageOps.exif_transpose(image)
        if image.mode in {"RGBA", "LA", "P"}:
            rgba = image.convert("RGBA")
            image = Image.new("RGB", rgba.size, "white")
            image.paste(rgba, mask=rgba.getchannel("A"))
        image = image.convert("RGB")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise RuleError("Dosya okunamadı. Lütfen geçerli bir JPG veya PNG yükleyin.") from exc
    min_w, min_h = settings.PHOTO_MIN_SIZE
    if not lenient and (image.width < min_w or image.height < min_h):
        raise RuleError(f"Fotoğraf en az {min_w}×{min_h} piksel olmalıdır.")
    image.thumbnail((1200, 1500))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=90)
    data = out.getvalue()
    return ContentFile(data, name="foto.jpg"), hashlib.sha256(data).hexdigest()
