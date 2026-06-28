import asyncio
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from document_processor import run_job

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
UPLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Document Translator")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

jobs: dict = {}
executor = ThreadPoolExecutor(max_workers=2)

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

ALLOWED_EXTENSIONS = {
    ".pdf", ".docx", ".txt",
    ".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp",
}


@app.post("/translate")
async def translate(
    file: UploadFile = File(...),
    source_lang: str = Form(...),
    target_lang: str = Form(...),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}")

    job_id = str(uuid.uuid4())
    save_path = UPLOAD_DIR / f"{job_id}{ext}"

    content = await file.read()
    save_path.write_bytes(content)

    jobs[job_id] = {"status": "processing", "progress": 0, "message": "Queued…", "outputs": None}

    loop = asyncio.get_event_loop()
    loop.run_in_executor(
        executor,
        run_job,
        job_id,
        str(save_path),
        source_lang,
        target_lang,
        str(OUTPUT_DIR),
        jobs,
    )

    return {"job_id": job_id}


@app.get("/status/{job_id}")
async def status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    job = jobs[job_id]
    return {
        "job_id": job_id,
        "status": job["status"],
        "progress": job["progress"],
        "message": job["message"],
    }


@app.get("/download/{job_id}/{fmt}")
async def download(job_id: str, fmt: str):
    if job_id not in jobs:
        raise HTTPException(status_code=404, detail="Job not found")
    job = jobs[job_id]
    if job["status"] != "completed":
        raise HTTPException(status_code=400, detail="Job not completed yet")

    outputs: dict = job.get("outputs", {})
    fmt = fmt.lower()
    file_path = outputs.get(fmt)
    if not file_path or not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"Format '{fmt}' not available")

    media_types = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "txt": "text/plain; charset=utf-8",
    }
    return FileResponse(
        path=file_path,
        media_type=media_types.get(fmt, "application/octet-stream"),
        filename=f"translated.{fmt}",
    )


@app.get("/health")
async def health():
    return {"status": "ok"}
