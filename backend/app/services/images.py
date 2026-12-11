"""Upload validation + sanitising. Client filenames are never used on disk. Images are re-encoded (strips EXIF/metadata, fixes orientation)."""
import hashlib, io, logging, uuid
from pathlib import Path
from PIL import Image, ImageOps, UnidentifiedImageError
from ..config import Settings

log = logging.getLogger("rockfall.images")
class ImageRejected(ValueError): pass
JPEG, PNG = b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n"

def storage_path(settings: Settings, sub="uploads") -> Path:
    p = Path(settings.storage_dir) / sub; p.mkdir(parents=True, exist_ok=True); return p

def validate_and_store(data: bytes, original_name: str, declared_type: str | None, settings: Settings) -> dict:
    if not data: raise ImageRejected("empty file")
    if len(data) > settings.max_upload_mb * 1024 * 1024: raise ImageRejected(f"file larger than {settings.max_upload_mb} MB")
    if not (data.startswith(JPEG) or data.startswith(PNG)): raise ImageRejected("only JPEG and PNG images are accepted (file signature check failed)")
    if declared_type and declared_type.lower() not in ("image/jpeg", "image/png", "image/jpg"): raise ImageRejected(f"unsupported content type '{declared_type}'")
    Image.MAX_IMAGE_PIXELS = settings.max_image_pixels
    try:
        with Image.open(io.BytesIO(data)) as im: im.verify()
        im = Image.open(io.BytesIO(data)); im.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as e:
        raise ImageRejected(f"corrupt or unreadable image ({type(e).__name__})")
    im = ImageOps.exif_transpose(im).convert("RGB"); w, h = im.size
    if w < 32 or h < 32: raise ImageRejected("image too small (minimum 32x32 px)")
    name = uuid.uuid4().hex + ".jpg"; path = storage_path(settings) / name
    im.save(path, "JPEG", quality=92)
    return dict(stored_filename=name, width=w, height=h, sha256=hashlib.sha256(data).hexdigest(), size_bytes=len(data), content_type="image/jpeg",
                original_filename=(Path(original_name or "upload").name[:255] or "upload"))

def image_file(settings: Settings, stored_filename: str) -> Path:
    if "/" in stored_filename or "\\" in stored_filename or ".." in stored_filename: raise ImageRejected("bad filename")
    return storage_path(settings) / stored_filename
