# Assignment Similarity Detector (Similix)

**Live Website:** https://assignment-similarity-detector-p1p7.vercel.app/  
**Public Document Upload Link:** https://assignment-similarity-detector-p1p7.vercel.app/submit  
**GitHub Pages Mirror:** https://amitoj0024.github.io/Assignment-Similarity-Detector/

[![Backend CI](https://github.com/amitoj0024/Assignment-Similarity-Detector/actions/workflows/deploy.yml/badge.svg)](https://github.com/amitoj0024/Assignment-Similarity-Detector/actions/workflows/deploy.yml)
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/amitoj0024/Assignment-Similarity-Detector)
[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https://github.com/amitoj0024/Assignment-Similarity-Detector)

A full-stack web application designed for educators to collect student assignments (`.pdf`, `.docx`, `.txt`), detect textual similarity across every unique submission pair, inspect side-by-side highlighted matching passages, and export downloadable PDF similarity reports.

> **Academic Review Notice:** Similarity percentages and categories (`High`, `Medium`, `Low`) are review indicators for instructors and never constitute standalone proof of plagiarism.

---

## Live Links & Public Document Upload Portal

| Target | Live URL | Notes |
| --- | --- | --- |
| **Live Web App (Vercel)** | https://assignment-similarity-detector-p1p7.vercel.app/ | Teacher Similarity Detector connected to the live Flask API. |
| **Public Document Upload Link** | https://assignment-similarity-detector-p1p7.vercel.app/submit | Share this link so anyone can upload `.pdf`, `.docx`, or `.txt` documents. |
| **GitHub Pages Mirror** | https://amitoj0024.github.io/Assignment-Similarity-Detector/ | Static frontend deployed via GitHub Actions, connected to the live backend API. |
| **Backend REST API (Vercel)** | https://assignment-similarity-detector-2zcf.vercel.app/api/health | Live Python + Flask + NLP similarity backend. |
| **GitHub Codespaces (Full Stack)** | [Open in GitHub Codespaces](https://codespaces.new/amitoj0024/Assignment-Similarity-Detector) | Run full local dev stack inside GitHub. |
| **GitHub Container Registry** | `docker pull ghcr.io/amitoj0024/assignment-similarity-detector:latest` | Full-stack Docker image published on GitHub (`ghcr.io`). |

---

## Key Features

- **Public Document Submission Link (`/submit`)** — Drag-and-drop multi-file uploader supporting PDF, DOCX, and TXT with live upload progress, validation, and instant text extraction.
- **Hybrid NLP Similarity Engine** — Combines NLTK preprocessing (tokenization, stopword removal, WordNet lemmatization), Scikit-learn TF-IDF + Cosine similarity (70% weight), and 4-word N-gram Jaccard overlap (30% weight).
- **Side-by-Side Passage Highlighting** — Sentence-level `difflib.SequenceMatcher` + shared phrase spans highlight exact overlapping sections inside original student texts.
- **Downloadable PDF Reports** — Generate real comparison PDF reports (`/api/report/<id>/pdf`) and overall summary PDF reports (`/api/reports/summary/pdf`) from SQLite data via PyMuPDF.
- **Teacher Auth, Dashboard, History & Settings APIs** — Session-based authentication (Werkzeug password hashing), real SQLite analytics aggregations, searchable/filterable analysis history, and persistent threshold settings.
- **Security Hardened** — Parameterized SQL queries, strict extension & file-size validation, path-traversal protection, encrypted PDF detection, and baseline HTTP security headers.

---

## Tech Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 19, Vite 6, Axios, Tailwind CSS v4, React Router DOM, Lucide React, Recharts |
| **Backend** | Python 3.12+, Flask 3, Flask-CORS, Gunicorn, SQLite |
| **NLP & Parsing** | Scikit-learn (TF-IDF / Cosine), NLTK (`punkt_tab`, `stopwords`, `wordnet`), PyMuPDF (`fitz`), `python-docx` |
| **Testing & CI/CD** | Pytest (31 automated unit & integration tests), GitHub Actions, GitHub Pages, GHCR, GitHub Codespaces |

---

## Project Structure

```text
Assignment-Similarity-Detector/
├── .devcontainer/
│   └── devcontainer.json         # Full-stack GitHub Codespaces config (Python + Node + port 5001)
├── .github/
│   └── workflows/
│       └── deploy.yml            # GitHub Actions: pytest CI -> GitHub Pages + GHCR Docker image
├── Dockerfile                    # Multi-stage image (React dist + Flask + NLTK + Gunicorn)
├── demo/                         # Sample TXT/PDF/DOCX submissions to verify the model
│   ├── student_1.txt
│   ├── student_2.pdf
│   ├── student_3.docx
│   └── README.md
├── README.md
├── backend/
│   ├── app.py                    # Flask app factory, API blueprints, & SPA static serving
│   ├── config.py                 # Environment-driven configuration
│   ├── requirements.txt
│   ├── database/
│   │   ├── schema.sql            # SQLite schema with foreign keys & cascading deletes
│   │   └── db.py                 # Parameterized CRUD helpers & password hashing
│   ├── routes/
│   │   ├── auth_routes.py        # /api/auth/* (register, login, logout, me, profile)
│   │   ├── dashboard_routes.py   # /api/dashboard (live stats, distribution, activity)
│   │   ├── upload_routes.py      # /api/upload, /api/assignments, /api/clear
│   │   ├── analysis_routes.py    # /api/analyze
│   │   ├── result_routes.py      # /api/health, /api/results, /api/report/<id>
│   │   ├── history_routes.py     # /api/history (search, filter, sort)
│   │   ├── report_routes.py      # /api/reports/summary & PDF downloads
│   │   └── settings_routes.py    # /api/settings (GET/PUT persistent thresholds)
│   ├── services/
│   │   ├── file_reader.py        # PDF, DOCX, TXT validation & text extraction
│   │   ├── preprocessing.py      # NLTK tokenization, stopwords, lemmatization
│   │   ├── similarity.py         # TF-IDF cosine + N-gram similarity engine
│   │   ├── passage_matcher.py    # difflib passage matching & highlight spans
│   │   ├── ranking.py            # Score classification & ranking
│   │   ├── pdf_report.py         # PyMuPDF PDF report generator
│   │   └── settings_store.py     # SQLite settings persistence
│   └── tests/
│       ├── test_api.py
│       ├── test_new_endpoints.py
│       ├── test_reader.py
│       └── test_similarity.py
└── frontend/
    ├── vite.config.js            # Dynamic VITE_BASE_PATH + /api dev proxy
    ├── package.json
    └── src/
        ├── App.jsx               # Main teacher detector & route handling
        ├── components/
        │   └── PublicUploadPage.jsx  # Public /submit document upload portal
        └── services/
            └── api.js            # Centralized Axios API client
```

---

## Enabling GitHub Pages in Your Repository

1. Open **Settings → Pages** in `https://github.com/amitoj0024/Assignment-Similarity-Detector`.
2. Under **Build and deployment → Source**, select **GitHub Actions**.
3. Wait for the **Backend CI** workflow in the **Actions** tab to finish.
4. Your site is live at:
   - `https://amitoj0024.github.io/Assignment-Similarity-Detector/`
   - `https://amitoj0024.github.io/Assignment-Similarity-Detector/submit`

---

## Local Development Setup

### 1. Clone the Repository

```bash
git clone https://github.com/amitoj0024/Assignment-Similarity-Detector.git
cd Assignment-Similarity-Detector
```

### 2. Backend Setup (Flask + SQLite + NLTK)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m nltk.downloader -d nltk_data punkt_tab stopwords wordnet
python app.py
```

The backend runs at `http://127.0.0.1:5001` (set `PORT=5000` if you prefer port 5000).

### 3. Frontend Setup (React + Vite)

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173/` for the detector workspace or `http://localhost:5173/submit` for the public document upload page.

### 4. Run Backend Tests

```bash
backend/.venv/bin/pytest backend/tests -v
```

### 5. Quick demo check

Upload the three files in [`demo/`](demo/) (`student_1.txt`, `student_2.pdf`,
`student_3.docx`) in the web app and click **Check similarity**. They share most
of their text, so you should see 3 pairs at roughly 70–80% similarity with shared
passages highlighted. The same flow is verified automatically by:

```bash
backend/.venv/bin/pytest backend/tests/test_demo_files.py -v
```

---

## REST API Reference

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Health check |
| `POST` | `/api/auth/register` | Register a teacher account |
| `POST` | `/api/auth/login` | Sign in and start a server session |
| `POST` | `/api/auth/logout` | End active session |
| `GET` | `/api/auth/me` | Fetch authenticated teacher profile |
| `PUT` | `/api/auth/profile` | Update teacher name or password |
| `GET` | `/api/dashboard` | Live stats, similarity distribution, top matches, activity feed |
| `POST` | `/api/upload` | Upload PDF/DOCX/TXT (`multipart/form-data`) or pasted JSON |
| `GET` | `/api/assignments` | List all uploaded assignments |
| `DELETE` | `/api/assignments/<id>` | Delete a single uploaded assignment |
| `DELETE` | `/api/clear` | Clear all uploaded assignments, files, and analysis logs |
| `POST` | `/api/analyze` | Run pairwise TF-IDF + Cosine + N-gram similarity & passage matching |
| `GET` | `/api/results` | List all similarity results ranked highest first |
| `GET` | `/api/results/<id>` | Detailed comparison result with texts, passages, and highlights |
| `GET` | `/api/history` | Search, filter (`category`, `date_from`, `date_to`), and sort history |
| `GET` | `/api/report/<id>` | Detailed JSON comparison report (add `?format=pdf` for PDF) |
| `GET` | `/api/report/<id>/pdf` | Download comparison report as PDF |
| `GET` | `/api/reports/summary` | Overall analytics summary JSON |
| `GET` | `/api/reports/summary/pdf` | Download overall summary report as PDF |
| `GET` / `PUT` | `/api/settings` | Read or update persisted similarity thresholds & upload settings |

---

## License

Built for educational and hackathon demonstration purposes.
