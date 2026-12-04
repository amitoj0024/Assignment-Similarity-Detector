# Demo assignments (TXT / PDF / DOCX)

Three sample submissions in each supported upload format. They share the same
body text about stacks and differ only in a short final paragraph, so they are
useful for checking that text extraction and the similarity engine work.

| File | Format | Notes |
| --- | --- | --- |
| `student_1.txt` | Plain text | Shared answer + short unique sentence |
| `student_2.pdf` | PDF (PyMuPDF) | Shared answer + short unique sentence |
| `student_3.docx` | Word document | Shared answer, unique sentence, and a table (tests table extraction) |

## Try it in the web app

1. Start the backend (`python app.py` from `backend/`) and the frontend (`npm run dev` from `frontend/`).
2. Open `http://localhost:5173/`.
3. Select all three files from this `demo/` folder in the upload control.
4. Click **Check similarity**.

Expected: 3 unique pairs, roughly 70–80% overall similarity, `High`/`Medium`
categories, and 8 matching passages per pair.

## Verify automatically

```bash
backend/.venv/bin/pytest backend/tests/test_demo_files.py -v
```

The test uploads all three files through the real Flask API, runs `/api/analyze`,
and asserts that shared passages are detected and a PDF report can be generated.
