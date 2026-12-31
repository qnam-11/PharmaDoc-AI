# PharmaDoc AI

A small FastAPI service with two features:

1. **License extraction.** Upload a JPEG or PNG photo of a sample Vietnamese pharmacy license and get structured JSON plus the fields that need human review.
2. **Product matching.** Send a messy product name and get the closest catalog products with scores, or `uncertain` when the answer is not safe to accept.

The evaluation script also measures field accuracy, silent errors, latency, token usage, and matching accuracy.

## How it works

```mermaid
flowchart LR
    A[License image] --> B[Gemini vision LLM]
    B --> C[Pydantic License schema]
    C --> D[Rule checks in validate.py]
    D --> E[needs_review list]
    E --> F[Human review]
    C --> G[Structured JSON response]
    E --> G
```

- `app/schemas.py` defines the license shape and response.
- `app/extract.py` asks Gemini for schema-constrained JSON and retries once if all six fields are blank.
- `app/validate.py` checks required fields, the license number pattern, and dates with code (not model confidence).
- `app/match.py` normalizes Vietnamese text, blocks strength mismatches, and scores candidates with RapidFuzz.
- `app/main.py` exposes `/health`, `/licenses/extract`, and `/products/match`.
- `scripts/evaluate.py` compares extraction results with `data/truth.json` and runs the matching cases.

## Setup

Requires Python 3.11+, Git, and a free Gemini API key from Google AI Studio.

```bash
python -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Create `.env`:

```text
GEMINI_API_KEY=your-key-here
GEMINI_MODEL=gemini-3.5-flash-lite
```

Generate the 30 fake sample licenses and truth file:

```bash
python scripts/make_licenses.py
```

Every generated image is marked `SAMPLE - NOT A REAL DOCUMENT`. The script picks a Vietnamese-capable font for Windows, macOS, or Linux.

## Run

```bash
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` to try both endpoints.

Examples:

```bash
curl -X POST http://127.0.0.1:8000/products/match \
  -H "Content-Type: application/json" \
  -d '{"query": "AMOXICILIN 500mg"}'

curl -X POST http://127.0.0.1:8000/licenses/extract \
  -F "file=@data/licenses/license_00.jpg"
```

## Tests

```bash
pytest -q
```

Tests make no external API calls.

## Evaluation

With a real `GEMINI_API_KEY` in `.env`:

```bash
python -m scripts.evaluate
```

`app/extract.py` retries an all-blank result once, so the API uses the same retry. The script sleeps 7 seconds between license calls to stay under free-tier rate limits, writes `results/extraction.csv`, reports first-try and after-retry accuracy separately, and writes any still-empty images to `results/review_queue.json`.

### Results

Results from the evaluation run in `results/extraction.csv` (30 synthetic licenses). First attempts and the single retry are reported separately.

| Metric | Result |
| --- | --- |
| Extraction, first try: 5 core fields (30 images) | 96.7% per field (29/30 each) |
| Extraction, first try: `expiry_date` (only 10 images have one) | 100% (10/10) |
| Extraction, first try: fully correct images | 96.7% (29/30) |
| Extraction, after one retry of an empty result: all fields | 100% (30/30; `expiry_date` 10/10 where present) |
| Silent errors (wrong value not flagged) | 0.0% (first try and after retry) |
| Extraction latency, 30 first attempts: p50 / p95 | 2820 ms / 13,490 ms |
| Tokens, 30 first attempts: input / output | 34,276 / 3,454 |
| Retry call tokens (`license_02.jpg`): input / output | 1,145 / 99 |
| Cost per document | $0 on free tier; paid cost not calculated for `gemini-3.5-flash-lite` (measured token counts shown above) |
| OCR baseline accuracy: license number | 96.7% (29/30) |
| OCR baseline accuracy: issue date | 96.7% (29/30) |
| Matching accuracy, tuning split (25 cases, threshold 65, margin 5) | 100% (25/25), 0 wrong accepts |
| Matching accuracy, held-out split (25 cases) | 100% (25/25), 0 wrong accepts |
| Matching accuracy, all 50 cases | 100% (50/50), 0 wrong accepts |

- `expiry_date` is reported only on the 10 licenses that have an expiry date; the other 20 licenses do not test expiry extraction.
- On its first attempt, `license_02.jpg` returned all six fields empty after 19,082 ms and 415 output tokens. It was fully flagged for review (no silent error). The single automatic retry returned all fields correctly in 1,524 ms using 1,145 input / 99 output tokens, so no images remain in the review queue.
- `license_02.jpg` was also run 5 more times to investigate the empty response. All 5 returned the correct fields with finish reason `STOP`, latency 1.3–2.1 s, and 1,145 input / 99 output tokens (1,092 image + 53 text tokens; 1,244 total). Raw responses, finish reasons, and token breakdowns are in `results/license_02_runs.json` (local, gitignored). The original empty response was not reproducible and is treated as transient.
- OCR ties Gemini on the two fields tested. Harder photos are needed to compare reading accuracy.

The matching threshold and margin were chosen on the first 25 cases in `data/match_cases.csv`; the second 25 cases were reported separately without retuning.

## Failures found and changes made

1. **Matching threshold was too strict.** At the plan's default threshold of 75, typo and accent-free queries such as `AMOXICILIN 500mg`, `cetirizin 10mg`, `omeprazol 40mg`, and `amlodipin 5mg` scored 66–73 and returned `uncertain`. I tuned the threshold on the 25 tuning cases, picked 65 with margin 5, and did not change it after checking the held-out 25 cases.
2. **License generator assumed a Linux font path.** The original `/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf` path does not exist on Windows. `scripts/make_licenses.py` now chooses a Windows, macOS, or Linux Vietnamese-capable font and falls back to Pillow's default font. I opened generated images and confirmed Vietnamese accents render.
3. **Evaluation lost progress on Ctrl+C and retried quota errors.** Results were previously written only at the end, so an interrupt lost completed calls; a later version also marked failed files as done and kept calling after a daily quota error. The script now saves after every image, resumes only successful images, and stops immediately on 429 quota exhaustion. Transient 503/504 errors remain incomplete and are retried on the next run.
4. **Free-tier quota and transient API errors blocked the first full live run.** Many calls returned transient 503/504 errors, then the daily limit (20 requests/day for `gemini-3.5-flash-lite`) was exhausted. Later, `license_24.jpg` failed once and did not scan, but succeeded on retry; the failure was a transient API error, not the image. `license_02.jpg` returned all six fields empty on its first attempt (19,082 ms, 415 output tokens) and was fully flagged for review, with no silent error. One automatic retry returned all fields correctly (1,524 ms, 99 output tokens), and 5 further investigation runs all succeeded with finish reason `STOP` and 99 output tokens.
5. **The all-empty retry check missed empty strings.** The first empty result came back as empty strings rather than `None`. The retry now lives in `app/extract.py`, treats `None`, empty strings, and whitespace-only values as blank, and retries once for both the API and evaluation. `evaluate.py` keeps first-try and after-retry accuracy separate.

## Known limits

- All license images are synthetic, single-column layouts generated by one script (some rotated or blurred); they are not real phone photos.
- Only 10 of 30 licenses have an expiry date; expiry accuracy is reported on those 10 only, and the other 20 do not test expiry extraction.
- The license number check `\d+/[A-ZĐ\-]+` fits the generated fake data only; real pharmacy license formats will need adjusting.
- The catalog has 104 synthetic rows, not a real product database.
- Matching does not convert strength units (`0.5g` is not treated as `500mg`), so queries must use the unit in the catalog.
- Product matching can return `uncertain` for valid products when the strength is missing; this is intentional to avoid wrong-strength matches.
- Matching accuracy on 50 hand-written cases is small-sample evidence, not a production benchmark.

## Data safety

- No real pharmacy documents or personal data are used. All 30 licenses are generated fakes marked SAMPLE.
- The Gemini API key stays in `.env`, which is ignored by Git.
- Uploaded images are sent to an external API (Google Gemini) for extraction.
- On the free tier, content sent to Google may be used to improve its products; do not send real documents with personal data.

## OCR baseline

Install Tesseract with Vietnamese data, then run:

```bash
# Ubuntu
sudo apt install tesseract-ocr tesseract-ocr-vie
python scripts/ocr_baseline.py
```

On Windows, `scripts/ocr_baseline.py` also checks the default `C:\Program Files\Tesseract-OCR` install path if `tesseract` is not on PATH, and uses `~/tessdata/vie.traineddata` if present when the default tessdata folder lacks Vietnamese.

The baseline checks only `license_number` and `issue_date` so it can be compared with the LLM.

## Docker

```bash
docker build -t pharmadoc .
docker run --env-file .env -p 8000:8000 pharmadoc
```

Then check `http://127.0.0.1:8000/health`. The image copies `data/catalog.csv` because matching needs it at startup.

## CV bullets

- Built a FastAPI service that extracts six fields from sample Vietnamese pharmacy licenses into schema-validated JSON with 0% silent errors; 29/30 licenses fully correct on first try (96.7% per core field; expiry 10/10 where present), and 30/30 after one automatic retry of an empty response.
- Built product matching that rejects strength mismatches and flags uncertain cases, with 100% accuracy on 50 hand-written test cases (25 tuning / 25 held out) and 0 wrong accepts.
