import io
import os
import zipfile

import fitz  # PyMuPDF
from docx import Document
from docx.shared import Inches
from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas as rl_canvas

from image_processor import translate_image
from translator import Translator


def _set(jobs: dict, job_id: str, progress: int, message: str, status: str = "processing"):
    jobs[job_id].update({"progress": progress, "message": message, "status": status})


# ---------------------------------------------------------------------------
# PDF — native text replacement, images stay in place
# ---------------------------------------------------------------------------

def _translate_page_native(page, translator, src_lang, tgt_lang, all_text):
    """Replace text blocks in-place using PyMuPDF. Images are untouched."""
    blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]

    for block in blocks:
        if block.get("type") != 0:
            continue  # type 1 = image — leave it exactly where it is

        block_rect = fitz.Rect(block["bbox"])

        # Gather all text in the block (line by line)
        lines_text = []
        font_size = 11.0
        for line in block.get("lines", []):
            parts = []
            for span in line.get("spans", []):
                t = span.get("text", "")
                if t:
                    parts.append(t)
                    font_size = span.get("size", font_size)
            if parts:
                lines_text.append("".join(parts))

        full_text = " ".join(lines_text).strip()
        if not full_text:
            continue

        translated = translator.translate(full_text, src_lang, tgt_lang)
        all_text.append(translated)

        # White-out original text area (with 1px padding)
        pad = fitz.Rect(block_rect.x0 - 1, block_rect.y0 - 1, block_rect.x1 + 1, block_rect.y1 + 1)
        page.draw_rect(pad, color=(1, 1, 1), fill=(1, 1, 1))

        # Insert translated text; auto-shrink font until it fits in the box
        for scale in (1.0, 0.88, 0.76, 0.64, 0.52):
            rc = page.insert_textbox(
                block_rect,
                translated + " ",      # trailing space avoids edge-clipping
                fontsize=font_size * scale,
                fontname="helv",
                color=(0, 0, 0),
                align=fitz.TEXT_ALIGN_LEFT,
            )
            if rc >= 0:
                break


def _translate_page_image(page, translator, src_lang, tgt_lang):
    """For image-only (scanned) pages: OCR overlay, re-insert as full-page image."""
    # Render at 1x so the image stays the same physical size as the original page
    pix = page.get_pixmap(matrix=fitz.Matrix(1, 1))
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    img = translate_image(img, translator, src_lang, tgt_lang)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)

    # Cover the page with the translated image
    page.clean_contents()
    page.insert_image(page.rect, stream=buf.read())


def process_pdf(
    file_path: str,
    translator: Translator,
    src_lang: str,
    tgt_lang: str,
    output_dir: str,
    job_id: str,
    jobs: dict,
) -> dict:
    doc = fitz.open(file_path)
    total = len(doc)
    all_text: list = []

    for page_num, page in enumerate(doc):
        pct = 10 + int(72 * page_num / max(total, 1))
        _set(jobs, job_id, pct, f"Translating page {page_num + 1} of {total}…")

        blocks = page.get_text("dict")["blocks"]
        has_text = any(b.get("type") == 0 for b in blocks)

        if has_text:
            _translate_page_native(page, translator, src_lang, tgt_lang, all_text)
        else:
            _translate_page_image(page, translator, src_lang, tgt_lang)

    _set(jobs, job_id, 85, "Saving outputs…")

    pdf_path = os.path.join(output_dir, f"{job_id}_translated.pdf")
    doc.save(pdf_path, garbage=4, deflate=True)

    txt_path = os.path.join(output_dir, f"{job_id}_translated.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(all_text))

    docx_path = os.path.join(output_dir, f"{job_id}_translated.docx")
    d = Document()
    for t in all_text:
        d.add_paragraph(t)
    d.save(docx_path)

    return {"pdf": pdf_path, "docx": docx_path, "txt": txt_path}


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------

def _is_toc_paragraph(para) -> bool:
    """Return True for paragraphs that belong to a Table of Contents."""
    style = (para.style.name or "").lower()
    return (
        style.startswith("toc")
        or "table of contents" in style
        or "inhaltsverzeichnis" in style
        or "contents heading" in style
    )


def _translate_para(para, translator, src_lang, tgt_lang) -> str:
    """
    Translate a paragraph in-place and return the translated text.
    Handles both normal runs and hyperlink-wrapped runs safely.
    Never calls para.clear() to avoid destroying TOC field codes.
    """
    text = para.text.strip()
    if not text:
        return ""
    translated = translator.translate(text, src_lang, tgt_lang)
    if para.runs:
        # Clear all runs except the first, put translation there.
        for run in para.runs[1:]:
            run.text = ""
        para.runs[0].text = translated
    # If runs is empty the text lives inside hyperlinks / field codes —
    # leave the paragraph XML untouched rather than clearing it.
    return translated


def process_docx(
    file_path: str,
    translator: Translator,
    src_lang: str,
    tgt_lang: str,
    output_dir: str,
    job_id: str,
    jobs: dict,
) -> dict:
    doc = Document(file_path)
    all_text: list = []
    total = len(doc.paragraphs)

    for i, para in enumerate(doc.paragraphs):
        pct = 10 + int(60 * i / max(total, 1))
        _set(jobs, job_id, pct, f"Translating paragraph {i + 1} of {total}…")
        if _is_toc_paragraph(para):
            continue  # leave TOC entries completely untouched
        translated = _translate_para(para, translator, src_lang, tgt_lang)
        if translated:
            all_text.append(translated)

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    if _is_toc_paragraph(para):
                        continue
                    translated = _translate_para(para, translator, src_lang, tgt_lang)
                    if translated:
                        all_text.append(translated)

    _set(jobs, job_id, 75, "Processing embedded images…")
    translated_images: list = []
    image_exts = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tiff", ".webp"}
    try:
        with zipfile.ZipFile(file_path) as z:
            for name in z.namelist():
                if name.startswith("word/media/") and os.path.splitext(name)[1].lower() in image_exts:
                    try:
                        raw = z.read(name)
                        img = Image.open(io.BytesIO(raw))
                        timg = translate_image(img, translator, src_lang, tgt_lang)
                        translated_images.append(timg)
                    except Exception:
                        pass
    except Exception:
        pass

    if translated_images:
        doc.add_paragraph("── Translated Images ──")
        for timg in translated_images:
            buf = io.BytesIO()
            timg.save(buf, format="PNG")
            buf.seek(0)
            doc.add_picture(buf, width=Inches(6))

    _set(jobs, job_id, 88, "Saving outputs…")

    docx_path = os.path.join(output_dir, f"{job_id}_translated.docx")
    doc.save(docx_path)

    txt_path = os.path.join(output_dir, f"{job_id}_translated.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(all_text))

    pdf_path = os.path.join(output_dir, f"{job_id}_translated.pdf")
    if translated_images:
        imgs = [i.convert("RGB") for i in translated_images]
        imgs[0].save(pdf_path, save_all=True, append_images=imgs[1:], format="PDF")
    else:
        _text_to_pdf(pdf_path, "\n\n".join(all_text))

    return {"pdf": pdf_path, "docx": docx_path, "txt": txt_path}


# ---------------------------------------------------------------------------
# Standalone image
# ---------------------------------------------------------------------------

def process_image_file(
    file_path: str,
    translator: Translator,
    src_lang: str,
    tgt_lang: str,
    output_dir: str,
    job_id: str,
    jobs: dict,
) -> dict:
    _set(jobs, job_id, 20, "Running OCR on image…")
    img = Image.open(file_path)
    translated_img = translate_image(img, translator, src_lang, tgt_lang)
    rgb = translated_img.convert("RGB")

    _set(jobs, job_id, 80, "Saving outputs…")

    # Use source image DPI so the PDF page matches the original physical size.
    # Fall back to 96 dpi (screen resolution) if metadata is absent.
    src_dpi = img.info.get("dpi", (96, 96))
    if isinstance(src_dpi, (int, float)):
        src_dpi = (src_dpi, src_dpi)
    dpi = (max(src_dpi[0], 72), max(src_dpi[1], 72))

    pdf_path = os.path.join(output_dir, f"{job_id}_translated.pdf")
    rgb.save(pdf_path, format="PDF", resolution=dpi[0])

    # DOCX: scale image to fit an A4-width column proportionally
    w_px, h_px = rgb.size
    docx_width = Inches(6)
    docx_path = os.path.join(output_dir, f"{job_id}_translated.docx")
    d = Document()
    buf = io.BytesIO()
    rgb.save(buf, format="PNG")
    buf.seek(0)
    d.add_picture(buf, width=docx_width)
    d.save(docx_path)

    txt_path = os.path.join(output_dir, f"{job_id}_translated.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write("(Image translation — see PDF for visual output)\n")

    return {"pdf": pdf_path, "docx": docx_path, "txt": txt_path}


# ---------------------------------------------------------------------------
# Plain text
# ---------------------------------------------------------------------------

def process_txt(
    file_path: str,
    translator: Translator,
    src_lang: str,
    tgt_lang: str,
    output_dir: str,
    job_id: str,
    jobs: dict,
) -> dict:
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        raw = f.read()

    paragraphs = [p.strip() for p in raw.split("\n\n") if p.strip()]
    translated_parts: list = []

    for i, para in enumerate(paragraphs):
        pct = 10 + int(75 * i / max(len(paragraphs), 1))
        _set(jobs, job_id, pct, f"Translating block {i + 1} of {len(paragraphs)}…")
        translated_parts.append(translator.translate(para, src_lang, tgt_lang))

    translated = "\n\n".join(translated_parts)

    _set(jobs, job_id, 88, "Saving outputs…")

    txt_path = os.path.join(output_dir, f"{job_id}_translated.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(translated)

    pdf_path = os.path.join(output_dir, f"{job_id}_translated.pdf")
    _text_to_pdf(pdf_path, translated)

    docx_path = os.path.join(output_dir, f"{job_id}_translated.docx")
    d = Document()
    for part in translated_parts:
        d.add_paragraph(part)
    d.save(docx_path)

    return {"pdf": pdf_path, "docx": docx_path, "txt": txt_path}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _text_to_pdf(output_path: str, text: str):
    c = rl_canvas.Canvas(output_path, pagesize=A4)
    w, h = A4
    margin = 2 * cm
    lh = 14
    y = h - margin
    for line in text.split("\n"):
        if y < margin:
            c.showPage()
            y = h - margin
        c.drawString(margin, y, line[:110])
        y -= lh
    c.save()


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def run_job(
    job_id: str,
    file_path: str,
    src_lang: str,
    tgt_lang: str,
    output_dir: str,
    jobs: dict,
):
    try:
        translator = Translator()
        _set(jobs, job_id, 5, "Loading translation models…")

        ext = os.path.splitext(file_path)[1].lower()
        handlers = {
            ".pdf":  process_pdf,
            ".docx": process_docx,
            ".png":  process_image_file,
            ".jpg":  process_image_file,
            ".jpeg": process_image_file,
            ".bmp":  process_image_file,
            ".tiff": process_image_file,
            ".webp": process_image_file,
            ".txt":  process_txt,
        }
        handler = handlers.get(ext)
        if handler is None:
            raise ValueError(f"Unsupported file type: {ext}")

        outputs = handler(file_path, translator, src_lang, tgt_lang, output_dir, job_id, jobs)

        jobs[job_id].update(
            {"status": "completed", "progress": 100, "message": "Translation complete!", "outputs": outputs}
        )
    except Exception as exc:
        jobs[job_id].update({"status": "error", "progress": 0, "message": str(exc)})
