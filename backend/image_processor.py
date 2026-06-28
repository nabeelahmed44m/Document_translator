"""
Image OCR + translation overlay using Tesseract.
- PSM 11 (sparse text): best for images with scattered labels / infographics
- Line-level grouping: translates each text line as a complete phrase without
  merging unrelated labels from different parts of the image
- Hard caps on font size and bounding-box size prevent runaway rendering
"""
import io
import os
import platform

import pytesseract
from PIL import Image, ImageDraw, ImageFont

LANG_MAP = {"de": "deu", "en": "eng"}
MAX_FONT = 36   # never render larger than this, prevents giant mis-detections
MAX_BOX_RATIO = 0.40  # skip boxes wider/taller than 40% of the image dimension


def get_font(size: int):
    size = max(9, min(int(size), MAX_FONT))
    system = platform.system()
    candidates = {
        "Darwin": [
            "/System/Library/Fonts/Helvetica.ttc",
            "/Library/Fonts/Arial.ttf",
        ],
        "Linux": [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ],
        "Windows": [
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/calibri.ttf",
        ],
    }
    for path in candidates.get(system, []):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _fit_font(draw, text: str, max_width: int, preferred_size: int):
    """Largest font ≤ MAX_FONT where text fits within max_width."""
    preferred_size = min(preferred_size, MAX_FONT)
    for size in range(preferred_size, 6, -1):
        font = get_font(size)
        bbox = draw.textbbox((0, 0), text, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            return font
    return get_font(7)


def translate_image(
    img: Image.Image,
    translator,
    src_lang: str,
    tgt_lang: str,
) -> Image.Image:
    """
    OCR at line level using PSM 11 (sparse text), translate each line as a
    complete phrase, overlay translated text at the original bounding box.
    Output is always the same pixel dimensions as input.
    """
    original_size = img.size
    img_w, img_h = original_size
    img = img.convert("RGB")

    tess_lang = "+".join(
        filter(None, [LANG_MAP.get(src_lang), LANG_MAP.get(tgt_lang, "eng")])
    )

    # PSM 11 = sparse text: find as much text as possible in no particular
    # order — ideal for infographics, vocabulary charts, scattered labels.
    data = pytesseract.image_to_data(
        img,
        lang=tess_lang,
        output_type=pytesseract.Output.DICT,
        config="--psm 11",
    )

    # Group words into lines: key = (block_num, par_num, line_num)
    lines: dict = {}
    n = len(data["text"])
    for i in range(n):
        word = data["text"][i].strip()
        conf = int(data["conf"][i])
        # Raise threshold and require real words (≥3 chars) to filter out
        # noise marks and illustration artefacts that Tesseract mis-reads.
        if not word or conf < 55 or len(word) < 3:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        if key not in lines:
            lines[key] = {
                "words": [],
                "x0": float("inf"), "y0": float("inf"),
                "x1": 0,            "y1": 0,
            }
        e = lines[key]
        e["words"].append(word)
        x, y, w, h = (
            data["left"][i], data["top"][i],
            data["width"][i], data["height"][i],
        )
        e["x0"] = min(e["x0"], x)
        e["y0"] = min(e["y0"], y)
        e["x1"] = max(e["x1"], x + w)
        e["y1"] = max(e["y1"], y + h)

    if not lines:
        return img

    draw = ImageDraw.Draw(img)

    for entry in lines.values():
        line_text = " ".join(entry["words"]).strip()
        if len(line_text) < 3:
            continue

        x0 = int(entry["x0"])
        y0 = int(entry["y0"])
        x1 = int(entry["x1"])
        y1 = int(entry["y1"])
        box_w = x1 - x0
        box_h = y1 - y0

        # Skip boxes that span most of the image — almost certainly a
        # mis-detection that would produce a giant white rectangle.
        if box_w > img_w * MAX_BOX_RATIO or box_h > img_h * MAX_BOX_RATIO:
            continue

        translated = translator.translate(line_text, src_lang, tgt_lang)

        # White-out original text region
        draw.rectangle([x0 - 1, y0 - 1, x1 + 1, y1 + 1], fill="white")

        preferred = min(max(9, int(box_h * 0.82)), MAX_FONT)
        font = _fit_font(draw, translated, max(box_w, 10), preferred)
        draw.text((x0, y0), translated, fill="black", font=font)

    # Guarantee output dimensions match input exactly
    if img.size != original_size:
        img = img.resize(original_size, Image.LANCZOS)

    return img


def image_to_pdf_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PDF")
    return buf.getvalue()
