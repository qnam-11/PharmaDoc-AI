# PharmaDoc AI — Work Done Log

This file records what was implemented, tested, fixed, and verified for the PharmaDoc AI project, from the initial setup through the Docker check.

## 1. Project setup

- Created a Python 3.13 virtual environment in `.venv/`.
- Installed the planned dependencies: FastAPI, Uvicorn, Pydantic, python-multipart, google-genai, python-dotenv, pandas, RapidFuzz, Pillow, pytest, httpx, and pytesseract.
- Created `.gitignore` for `.venv/`, `.env`, `__pycache__/`, `data/licenses/`, and `results/`.
- Created local `.env` with `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-3.8-flash` (gitignored).
- Created `pytest.ini` with `pythonpath = .`.
- Generated `requirements.txt` from the installed environment.

## 2. Fake license data

- Created `scripts/make_licenses.py`.
  - Generates 30 synthetic pharmacy license images in `data/licenses/` and the expected answers in `data/truth.json`.
  - Every image contains `SAMPLE - NOT A REAL DOCUMENT`.
  - Every third image has an expiry date, every third is rotated, and every third is blurred, producing 20 harder cases.
  - Added Windows/macOS/Linux font detection so Vietnamese accents render on Windows. Verified generated images visually; accents display correctly.
- Ran the generator: 30 JPEG images and `truth.json` exist.

## 3. License extraction and validation

Created:

- `app/schemas.py`
  - `License` Pydantic model with the six extraction fields.
  - `ExtractResponse` with data, `needs_review`, latency, and token counts.
- `app/extract.py`
  - Uses `google-genai` with `GEMINI_MODEL`, schema-constrained JSON output, the extraction prompt, a 60-second timeout, latency measurement, and token usage extraction.
- `app/validate.py`
  - Code-based checks for required fields, license number format, invalid/future issue dates, invalid/expired expiry dates, and expiry before issue date.
  - License number regex fits the fake data only (documented in README).

## 4. Product matching

- Created `data/catalog.csv` with 104 synthetic products, unique SKUs `P001`–`P104`, varied ingredients, strengths, and pack sizes.
- Created `app/match.py`:
  - Vietnamese accent removal and whitespace normalization.
  - Strength extraction for mg, mcg, g, ml, and IU.
  - Never offers candidates with the wrong strength.
  - RapidFuzz `token_set_ratio` scoring with top 3 candidates.
  - Returns `matched` or `uncertain`.
  - Tuned default threshold from 75 to **65** with margin 5 after testing on the first 25 matching cases.
- Created `data/match_cases.csv` with 50 hand-made cases covering typos, missing accents, reordered words, missing strength, wrong strength, and out-of-catalog queries.
  - First 25 cases used for tuning.
  - Last 25 cases used as held-out evaluation.

## 5. API

Created `app/main.py` with:

- `GET /health`
- `POST /licenses/extract`
  - Accepts JPEG/PNG only (`415` otherwise).
  - Enforces 5 MB limit (`413` otherwise).
  - Returns extraction data, review flags, latency, and token usage.
  - Returns `502` if extraction fails.
- `POST /products/match`
  - Validates query length (2–200 characters).
  - Returns matcher output.

## 6. Automated tests

Created:

- `tests/test_validate.py`
  - Good license, expired license, and bad license number/dates.
- `tests/test_match.py`
  - Missing strength is uncertain.
  - Wrong strength is never offered.
- `tests/test_api.py`
  - Rejects text upload with `415`.
  - Extraction endpoint works with a mocked extractor (no API call).
  - `/health` works.
  - `/products/match` returns `P001` for `paracetamol 500mg`.

Current result: **9 passed**.

## 7. Evaluation

Created `scripts/evaluate.py`:

- Compares Gemini extraction against `data/truth.json` for all 30 images.
- Computes per-field accuracy and silent errors.
- Tracks latency, token usage, and failed calls.
- Evaluates all 50 matching cases and reports wrong accepts.
- Writes `results/extraction.csv` and `results/extraction_meta.json`.
- Added resumability after a Ctrl+C interruption:
  - Saves after every image.
  - Resumes from successful images only.
  - Retries failed/incomplete images on the next run.
  - Stops immediately on 429 quota exhaustion.
  - Exits early if `GEMINI_API_KEY` is missing or still the placeholder.

### Extraction results (30/30 completed)

- Field accuracy: **93.3% per field** (28/30 images fully correct; max 6/6 per good image).
- Silent errors: **0.0%**.
- Latency: **p50 2820 ms**, **p95 13490 ms**.
- Tokens: **34,276 input / 3,454 output** across 30 calls (~1,143 input / 115 output per document).
- Cost: free tier $0; estimated paid Standard at Dec 2026 list pricing (~$0.75/M input, ~$3.75/M output) is about **$0.0013/document**.
- One image (`license_02.jpg`) returned all-null fields and was fully flagged for review (not a silent error).

### Matching results

- Tuning split (25 cases): **100% (25/25)**, 0 wrong accepts.
- Held-out split (25 cases): **100% (25/25)**, 0 wrong accepts.
- All 50 cases: **100% (50/50)**, 0 wrong accepts.

## 8. OCR baseline

- `scripts/ocr_baseline.py` compares Tesseract Vietnamese OCR with truth for `license_number` and `issue_date`.
- Issues fixed on Windows:
  - Tesseract was installed at `C:\Program Files\Tesseract-OCR\tesseract.exe` but not on PATH.
  - The install lacked Vietnamese data (`vie.traineddata`).
  - Downloaded `vie.traineddata` to `C:\Users\Admin\tessdata\vie.traineddata`.
  - Updated the script to fall back to the default Program Files Tesseract path and use `~/tessdata` when Vietnamese data is there.
- Ran baseline:
  - License number: **96.7% (29/30)**.
  - Issue date: **96.7% (29/30)**.

## 9. README and documentation

Updated `README.md` with:

- Problem description and Mermaid flow diagram (image -> Gemini -> schema -> rule checks -> human review).
- Setup, run, test, evaluation, OCR, and Docker commands.
- Results table with extraction, token, latency, cost, OCR, and matching results.
- Failures found and changes made.
- Known limits (synthetic clean images, fake-only license pattern, small catalog, no unit conversion).
- Data safety notes.
- CV bullets filled with actual measured numbers.

## 10. Docker verification

- Windows Docker Desktop was installed under `C:\Program Files\Docker`.
- Verified CLI at `C:\Program Files\Docker\Docker\resources\bin\docker.exe`.
- Started Docker Desktop because the engine/service was stopped.
- Reopening the terminal is needed because Docker was added to the machine PATH after the shell opened.
- Built the image successfully:
  - `docker build -t pharmadoc .`
- Ran and verified the container:
  - `GET /health` -> `{"status":"ok"}`
  - `POST /products/match` with `AMOXICILIN 500mg` -> matched `P003`
  - `GET /docs` -> 200 OK
- Stopped the test container after verification; local image `pharmadoc:latest` remains built.
- Repeated `GET /v1/models` 404 logs were explained: the app is not OpenAI-compatible and does not define `/v1/models`; this is harmless.

## 11. Git commits pushed to `origin/main`

- `43a0fda` Initial commit
- `4db9d42` Implement PharmaDoc AI service, tests, and evaluation scripts
- `199fed7` Save evaluation progress and resume after interruption
- `81ee085` Retry failed evaluation images and stop on quota errors
- `765ced0` Record completed extraction evaluation results
- `6f368f2` Run OCR baseline with Windows Tesseract fallback and record results

## 12. Current project status

- Day 1 setup: done
- Day 2 fake licenses: done (30 images + `truth.json`)
- Day 3 extraction: done
- Day 4 validation: done
- Day 5 product matching: done (104 catalog rows, 50 cases)
- Day 6 API: done
- Day 7 tests: done (`9 passed`)
- Day 8 evaluation: done
- Day 9 OCR baseline + Docker: done (OCR run locally; Docker image built and health checked)
- Day 10 README + CV: done

Local-only notes:

- `.env`, `data/licenses/`, `results/`, and `.venv/` are intentionally gitignored.
- `C:\Users\Admin\tessdata\vie.traineddata` is local-only and not committed.
- `PharmaDoc AI Project Build Plan.md` remains untracked user-provided planning file.
