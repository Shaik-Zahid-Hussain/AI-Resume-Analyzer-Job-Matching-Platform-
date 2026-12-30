# Resume Analyzer & Job Matcher

This branch (`fastapi-matcher`) adds a standalone Python implementation to the existing project. It compares uploaded resumes with a job description using **FastAPI, PostgreSQL and scikit-learn**. The browser form at `/` calls the same REST API documented at `/docs`.

The original Express/Prisma backend and React frontend remain in their directories. Their deployed sample report is separate from this implementation. This branch does not migrate existing accounts or change the hosted application.

## Run locally

Use Python 3.12 and a dedicated empty PostgreSQL database. The following assumes your local PostgreSQL user can create a database and connect via the default socket. For password authentication, supply your own DATABASE_URL in the environment. Keep credentials out of source control.

```sh
git clone -b fastapi-matcher https://github.com/Shaik-Zahid-Hussain/AI-Resume-Analyzer-Job-Matching-Platform-.git
cd AI-Resume-Analyzer-Job-Matching-Platform-
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
createdb matcher_local
export DATABASE_URL=postgresql:///matcher_local
python -m uvicorn matcher:app --host 127.0.0.1 --port 8000
```

Visit http://127.0.0.1:8000/ and upload a text-based PDF (up to ten pages), DOCX or UTF-8 TXT file up to 2 MiB. Paste a job description and select **Compare resume**. Scanned PDFs require OCR beforehand. No external AI service or API key is used.

## Try the API

```sh
printf 'Python PostgreSQL' > example-resume.txt
curl -F resume=@example-resume.txt -F 'job=Python PostgreSQL Docker' http://127.0.0.1:8000/api/matches
```

The response contains an ID, similarity percentage, matched skills (Python and PostgreSQL here) and missing terms (Docker). Save the ID before starting another comparison. Use it in `GET /api/matches/{id}` to fetch the report or `DELETE /api/matches/{id}` to remove the record. The Delete button on the page removes the currently displayed match.

## How the score works

1. Extract text in memory. Normalize case and aliases like Postgres and PostgreSQL.
2. Fit a TF-IDF vectorizer on the pair of documents. Multiply cosine similarity by 100 and round to two decimals.
3. Separately compare a small explicit vocabulary of technical skills from the job against the resume. Extend SKILLS and ALIASES in matcher.py for new terms.

The score measures word overlap. It cannot determine proficiency, understand negation or predict hiring outcomes. The tokenizer targets English technical text.

## Storage and tests

On startup, the app creates the resume_matches table if absent. It keeps extracted resume and job text, a JSONB result, UUID and timestamp until deletion. Uploaded binaries are not retained. This is a local demo without authentication. Anyone with the ID and server access can read or delete that report. Use synthetic data and keep the server on localhost. Public deployment needs access controls, upload isolation and retention policies.

Run the tests in the activated environment with a separate test database:

```sh
createdb matcher_test
DATABASE_URL=postgresql:///matcher_test python -m pytest -q test_matcher.py
```

Tests cover similarity, aliases, TXT and DOCX uploads, PostgreSQL persistence, retrieval, deletion, invalid documents and size limits.

---

## Original application documentation (legacy)

# AI Resume Analyzer & Job Matcher

Full-stack monorepo for resume analysis and job matching.

## Live demo

[Open the live application](https://resume-analyzer-frontend-j3fk.onrender.com/)

## Project structure

```text
.
├── frontend/          # React + TanStack Start + Vite application
├── backend/           # Express + Prisma REST API
├── README.md
└── .gitignore
```

## Run the applications

Frontend:

```powershell
cd frontend
npm install
npm run dev
```

Backend:

```powershell
cd backend
npm install
Copy-Item .env.example .env
npm run prisma:generate
npm run prisma:migrate
npm run dev
```

The frontend uses `http://localhost:5000/api/v1` for backend requests. The backend Swagger documentation is available at `http://localhost:5000/docs`.
