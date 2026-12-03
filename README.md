# Assignment Similarity Detector (Similix)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/amitoj0024/Assignment-Similarity-Detector)

A full-stack web application designed for educators to collect student assignments (`.pdf`, `.docx`, `.txt`), detect textual similarity across every unique submission pair, inspect side-by-side highlighted matching passages, and export downloadable PDF similarity reports.

> **Academic Review Notice:** Similarity percentages and categories (`High`, `Medium`, `Low`) are review indicators for instructors and never constitute standalone proof of plagiarism.

---

## Live Links & Public Document Upload Portal

Once deployed (see [One-Click Cloud Deployment](#one-click-cloud-deployment) below), the application exposes two primary URLs on a single domain:

| Route | Purpose |
| --- | --- |
| `https://<your-deployed-url>/` | **Teacher Similarity Detector** — View uploaded documents, run pairwise similarity analysis, inspect side-by-side highlighted passages, and download PDF reports. |
| `https://<your-deployed-url>/submit` | **Public Document Upload Link** — Share this URL with students or reviewers so anyone can drag-and-drop and upload `.pdf`, `.docx`, or `.txt` documents directly into the system. |

Teachers can also click **Share upload link** in the top navigation bar to copy the `/submit` URL to their clipboard in one click.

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
| **Testing** | Pytest (31 automated unit & integration tests) |
| **Deployment** | Multi-stage Docker (`Dockerfile`) + Render Blueprint (`render.yaml`) |

---

## Project Structure

```text
Assignment-Similarity-Detector/
├── Dockerfile                    # Multi-stage build (React dist + Flask + NLTK + Gunicorn)
├── render.yaml                   # 1-click Render Blueprint deployment config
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
    ├── vite.config.js            # Proxies /api to http://127.0.0.1:5001 in dev
    ├── package.json
    └── src/
        ├── App.jsx               # Main teacher detector & route handling
        ├── components/
        │   └── PublicUploadPage.jsx  # Public /submit document upload portal
        └── services/
            └── api.js            # Centralized Axios API client
```

---

## One-Click Cloud Deployment

This repository includes both `Dockerfile` and `render.yaml`, which build the React frontend and serve the entire full-stack application (UI + `/submit` public upload link + `/api/*`) from a single public HTTPS URL.

### Deploy on Render (Free Tier)

1. Push your latest commits to GitHub (`https://github.com/amitoj0024/Assignment-Similarity-Detector`).
2. Click the button below (or open the link):

   [![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/amitoj0024/Assignment-Similarity-Detector)

3. Sign in to Render, confirm the Blueprint from `render.yaml`, and click **Apply**.
4. Once live (e.g., `https://assignment-similarity-detector.onrender.com`), share:
   - **Upload Link for Anyone:** `https://assignment-similarity-detector.onrender.com/submit`
   - **Teacher Detector:** `https://assignment-similarity-detector.onrender.com/`

### Deploy with Docker (Any Cloud / VPS)

```bash
docker build -t assignment-similarity-detector .
docker run -p 5001:5001 -e SECRET_KEY="change-me-to-a-long-random-secret" assignment-similarity-detector
```

Open `http://localhost:5001/` (Detector) or `http://localhost:5001/submit` (Public Upload).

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
