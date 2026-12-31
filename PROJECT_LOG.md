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
  - Retries the call once when all six fields come back blank (including empty or whitespace-only strings); `extract_license` returns the final result with summed latency/tokens, while `extract_license_attempts` exposes both attempts for evaluation.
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
  - Mocked API retry test: first response is empty strings, second is correct, and the endpoint returns the second result with summed latency/tokens.
  - `/health` works.
  - `/products/match` returns `P001` for `paracetamol 500mg`.

Current result: **10 passed**.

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
- Added all-empty handling and separate reporting:
  - Retry lives in `app/extract.py`, shared by the API and evaluation; `extract_license_attempts` exposes first and retry attempts.
  - Treats `None`, empty strings, and whitespace-only fields as blank before retrying once.
  - `evaluate.py` reports first-try and after-retry accuracy separately and writes any still-empty images to `results/review_queue.json`.
  - Reports `expiry_date` only on the 10 licenses that actually have one.

### Extraction results (30/30 first attempts recorded, from `results/extraction.csv`)

Latest `python -m scripts.evaluate` summary:

```text
Resuming: 30/30 images already done
First-try accuracy (all 30 first attempts):
  license_number: 29/30 (96.7%), silent_error=0.0%
  pharmacy_name: 29/30 (96.7%), silent_error=0.0%
  address: 29/30 (96.7%), silent_error=0.0%
  responsible_person: 29/30 (96.7%), silent_error=0.0%
  issue_date: 29/30 (96.7%), silent_error=0.0%
  expiry_date (only 10 licenses have one): 10/10 (100.0%), silent_error=0.0%
After-retry accuracy (retried empty results once):
  license_number: 30/30 (100.0%), silent_error=0.0%
  pharmacy_name: 30/30 (100.0%), silent_error=0.0%
  address: 30/30 (100.0%), silent_error=0.0%
  responsible_person: 30/30 (100.0%), silent_error=0.0%
  issue_date: 30/30 (100.0%), silent_error=0.0%
  expiry_date (only 10 licenses have one): 10/10 (100.0%), silent_error=0.0%
Needs human review (still all-null after retry): []
completed first attempts: 30 of 30 | incomplete/failed: 0
retry calls: 1 | retry tokens in/out: 1145 99
p50 ms: 2820.0 p95 ms: 13489.6
tokens in/out: 34276 3454
match accuracy: 1.0 wrong accepts: 0
```

- **First try:** 29/30 images fully correct (96.7%); each of the 5 core fields **29/30 (96.7%)**; `expiry_date` **10/10 (100%)** on only the 10 licenses that have one; silent errors **0.0%**.
- **After one retry:** 30/30 images fully correct (100%); core fields **30/30**; `expiry_date` **10/10**; silent errors **0.0%**; review queue is empty.
- The earlier **93.3%** figure was stale documentation from when 28/30 images were counted before the `license_24.jpg` retry. The CSV itself has 29/30 fully correct first attempts (96.7% per core field), so there was no calculation bug in the summary.
- Latency (30 first attempts): **p50 2820 ms**, **p95 13489.6 ms**.
- Tokens (30 first attempts): **34,276 input / 3,454 output** (~1,143 input / 115 output per document). The one retry added 1,145 input / 99 output.
- Cost: free tier $0; estimated paid Standard at Dec 2026 list pricing (~$0.75/M input, ~$3.75/M output) is about **$0.0013/document**.
- An earlier run had a transient failure on `license_24.jpg`; it succeeded on retry and is in the scored CSV.
- `license_02.jpg` returned all six fields empty on its first attempt and was fully flagged for review (not a silent error); one automatic retry returned all fields correctly.

### `license_02.jpg` investigation

- First attempt: **19,082 ms**, **1,145 input / 415 output tokens**, all six fields empty; all required fields flagged for review, so **0 silent errors**.
- Automatic retry: **1,524 ms**, **1,145 input / 99 output tokens**, all six fields correct.
- Five investigation runs via `scripts/investigate_license_02.py`:
  - All **5/5** returned the exact truth fields.
  - Finish reason: **`STOP`** in all 5 runs.
  - Latency: **1,349–2,057 ms** (median 1,600 ms).
  - Tokens per run: **1,145 input / 99 output** (1,092 image + 53 text; 1,244 total; service tier `standard`).
- Raw responses, finish reasons, and token breakdowns are saved locally in `results/license_02_runs.json` (gitignored).
- Conclusion: the all-empty response was a one-off / not reproducible in 5 runs; the one-retry rule recovers it. First-try and after-retry results are reported separately and no images remain for review.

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
- User's run output:

```text
{'license_number': 0.9666666666666667, 'issue_date': 0.9666666666666667}
```

- License number: **96.7% (29/30)**.
- Issue date: **96.7% (29/30)**.
- OCR ties Gemini on the two fields tested. Harder photos are needed to compare reading accuracy.

## 9. README and documentation

Updated `README.md` with:

- Problem description and Mermaid flow diagram (image -> Gemini -> schema -> rule checks -> human review).
- Setup, run, test, evaluation, OCR, and Docker commands.
- Results table with first-try and after-retry extraction accuracy, `expiry_date` scored only on the 10 licenses that have one, token/latency/cost, OCR, and matching results.
- `license_02.jpg` investigation and retry details.
- Failures found and changes made, including the empty-string retry check in `app/extract.py`.
- Known limits (synthetic clean images, fake-only license pattern, small catalog, no unit conversion).
- Data safety notes.
- CV bullets filled with actual measured numbers.

## 10. Docker verification

- Windows Docker Desktop was installed under `C:\Program Files\Docker`.
- Verified CLI at `C:\Program Files\Docker\Docker\resources\bin\docker.exe`.
- Started Docker Desktop because the engine/service was stopped.
- Reopening the terminal is needed because Docker was added to the machine PATH after the shell opened.
- User's Docker run logs confirmed:
  - `GET /health` -> `200 OK`
  - `GET /docs` -> `200 OK`
  - `GET /openapi.json` -> `200 OK`
  - Repeated `GET /v1/models` -> `404 Not Found` (expected; the app is not OpenAI-compatible and does not define `/v1/models`, so this is harmless).
- Local image `pharmadoc:latest` is built; container was started with `docker run --env-file .env -p 8000:8000 pharmadoc`.

## 11. Git commits pushed to `origin/main`

- `43a0fda` Initial commit
- `4db9d42` Implement PharmaDoc AI service, tests, and evaluation scripts
- `199fed7` Save evaluation progress and resume after interruption
- `81ee085` Retry failed evaluation images and stop on quota errors
- `765ced0` Record completed extraction evaluation results
- `6f368f2` Run OCR baseline with Windows Tesseract fallback and record results
- `960608a` Add project work log
- `2b6a483` Move retry into `extract.py`, add `investigate_license_02.py`, fix docs

## 12. Current project status

- Day 1 setup: done
- Day 2 fake licenses: done (30 images + `truth.json`)
- Day 3 extraction: done
- Day 4 validation: done
- Day 5 product matching: done (104 catalog rows, 50 cases)
- Day 6 API: done
- Day 7 tests: done (`10 passed`)
- Day 8 evaluation: done (first try 96.7% per core field, expiry 10/10; 100% after one retry of an empty response; silent errors 0%)
- `license_02.jpg` investigation: done (5/5 correct, `finish_reason=STOP`, raw responses saved locally)
- Day 9 OCR baseline + Docker: done (OCR run locally; Docker image built and health checked)
- Day 10 README + CV: done (numbers corrected; CV bullet updated)

Local-only notes:

- `.env`, `data/licenses/`, `results/`, and `.venv/` are intentionally gitignored.
- `C:\Users\Admin\tessdata\vie.traineddata` is local-only and not committed.
- `PharmaDoc AI Project Build Plan.md` remains untracked user-provided planning file.
