"""The picture that people can add to a mod they share. It is always drawn anew, so nothing hidden in the old file is left."""
import io, warnings
from PIL import Image, ImageOps
import package

KINDS = [("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp")]


class Unusable(ValueError):
    pass


def prepare(path):
    """The bytes of a small JPG made from the user's picture. Raises Unusable."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path, formats=("PNG", "JPEG", "WEBP", "BMP")) as image:
                image = ImageOps.exif_transpose(image).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
        raise Unusable("This picture can't be used. Take a PNG or JPG, for example a screenshot.") from e
    image.thumbnail((1280, 1280))
    clean = Image.new("RGB", image.size, "#12121b")         # new, so nothing of the old file comes along
    clean.paste(image, mask=image.getchannel("A"))
    for quality in (85, 75, 65, 50, 35):
        out = io.BytesIO()
        clean.save(out, "JPEG", quality=quality)
        if out.tell() <= 200_000:
            break
    if wrong := package.look(package.PICTURE, out.getvalue()):
        raise Unusable(wrong[0])
    return out.getvalue()


def read(data):
    """A picture from someone else, as an image. None if anything is wrong with it."""
    if package.look(package.PICTURE, data):
        return None
    try:
        return Image.open(io.BytesIO(data), formats=("JPEG",)).convert("RGB")
    except (OSError, ValueError, SyntaxError):
        return None


def fill(image, size):
    """Cut so that it fills the space."""
    return ImageOps.fit(image, size)


def fit(image, most):
    """(width, height) that keeps the shape and is no larger than `most`."""
    scale = min(most[0] / image.width, most[1] / image.height)
    return max(1, round(image.width * scale)), max(1, round(image.height * scale))
