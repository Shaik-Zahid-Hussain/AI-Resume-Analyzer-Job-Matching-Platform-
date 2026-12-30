"""Small, local resume matcher. No external inference calls."""
import os
import re
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4
from zipfile import ZipFile

import psycopg
from docx import Document
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from psycopg.types.json import Jsonb
from pypdf import PdfReader
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

MAX_BYTES = 2 * 1024 * 1024
SKILLS = """Python FastAPI Flask Django Java JavaScript TypeScript React Node.js
SQL PostgreSQL MySQL MongoDB Redis Git Docker Linux Kubernetes AWS Azure
Pandas NumPy PySpark Databricks Scikit-learn C++ C# HTML CSS""".split()
ALIASES = {"postgres": "postgresql", "sklearn": "scikit-learn",
           "react.js": "react", "nodejs": "node.js", "js": "javascript"}
TOKEN = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*(?:\+\+|#)?")


def tokens(text):
    return [ALIASES.get(t, t) for t in TOKEN.findall(text.lower())]


def compare(resume, job):
    vectorizer = TfidfVectorizer(tokenizer=tokens, token_pattern=None,
                                 lowercase=False, sublinear_tf=True)
    matrix = vectorizer.fit_transform([resume, job])
    score = cosine_similarity(matrix[0], matrix[1])[0, 0]
    have, want = set(tokens(resume)), set(tokens(job))
    required = [s for s in SKILLS if s.lower() in want]
    return {"similarity": round(float(score) * 100, 2),
            "matched": [s for s in required if s.lower() in have],
            "missing": [s for s in required if s.lower() not in have]}


def extract(name, data):
    suffix = Path(name).suffix.lower()
    try:
        if suffix == ".txt":
            return data.decode("utf-8-sig")
        if suffix == ".pdf":
            pdf = PdfReader(BytesIO(data))
            if pdf.is_encrypted or len(pdf.pages) > 10:
                raise HTTPException(422, "Use an unlocked PDF of up to 10 pages.")
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
        if suffix == ".docx":
            with ZipFile(BytesIO(data)) as archive:
                if sum(f.file_size for f in archive.infolist()) > 12 * MAX_BYTES:
                    raise HTTPException(413, "Expanded document too large.")
            doc = Document(BytesIO(data))
            lines = [p.text for p in doc.paragraphs]
            lines.extend(c.text for t in doc.tables for r in t.rows for c in r.cells)
            return "\n".join(lines)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, "Cannot read this document. Try UTF-8 text.") from exc
    raise HTTPException(415, "Choose PDF, DOCX or TXT.")


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5)


@asynccontextmanager
async def lifespan(app):
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS resume_matches (
            id UUID PRIMARY KEY, resume_text TEXT NOT NULL, job_text TEXT NOT NULL,
            result JSONB NOT NULL, created_at TIMESTAMPTZ DEFAULT now())""")
    yield


app = FastAPI(title="Resume matcher", lifespan=lifespan)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).with_name("matcher.html"))


@app.post("/api/matches", status_code=201)
def create_match(resume: UploadFile = File(...), job: str = Form(..., max_length=20000)):
    data = resume.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Resume exceeds 2 MiB.")
    text = extract(resume.filename or "", data).strip()
    job = job.strip()
    if len(text) > 100000:
        raise HTTPException(413, "Extracted text exceeds 100,000 characters.")
    if "\x00" in text + job or not tokens(text) or not tokens(job):
        raise HTTPException(422, "Provide readable resume and job text. Scans need OCR.")
    result = compare(text, job)
    key = uuid4()
    with connect() as db:
        db.execute("INSERT INTO resume_matches (id,resume_text,job_text,result) VALUES (%s,%s,%s,%s)",
                   (key, text, job, Jsonb(result)))
    return {"id": key, **result}


@app.get("/api/matches/{key}")
def read_match(key: UUID):
    with connect() as db:
        row = db.execute("SELECT result FROM resume_matches WHERE id=%s", (key,)).fetchone()
    if not row:
        raise HTTPException(404, "Match not found.")
    return {"id": key, **row[0]}


@app.delete("/api/matches/{key}", status_code=204)
def delete_match(key: UUID):
    with connect() as db:
        if not db.execute("DELETE FROM resume_matches WHERE id=%s", (key,)).rowcount:
            raise HTTPException(404, "Match not found.")
