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
- `app/extract.py` asks Gemini for schema-constrained JSON, retries once if all six fields are blank, and retries temporary 5xx/timeout errors twice with backoff (not 429 quota).
- `app/validate.py` checks required fields, the license number pattern, and dates with code (not model confidence).
- `app/match.py` normalizes Vietnamese text, converts strengths to mg (`0.5g` = `500mg`), expands brand aliases, requires all active strengths for combination products, filters by dosage form, blocks strength mismatches, and scores candidates with RapidFuzz.
- `app/main.py` exposes `/health`, `/licenses/extract`, and `/products/match`.
- `scripts/evaluate.py` compares extraction results with a truth file, runs matching cases, and reports Wilson 95% confidence intervals.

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

Generate the 18 harder fake photos (3 layouts, perspective/glare/shadow/blur simulated in Pillow; not printer/camera photos):

```bash
python scripts/make_hard_licenses.py
```

This writes gitignored images in `data/hard_licenses/` plus tracked `data/hard_truth.json` and `data/hard_conditions.json`.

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

`app/extract.py` retries an all-blank result once and retries temporary 5xx/timeout errors twice with 1 s / 2 s backoff; 429 quota is not retried. The script sleeps 7 seconds between license calls to stay under free-tier rate limits, writes `results/extraction.csv`, reports first-try and after-retry accuracy with 95% confidence intervals, and writes any still-empty images to `results/review_queue.json`.

Run the hard photo set:

```bash
python -m scripts.evaluate --licenses-dir data/hard_licenses --truth data/hard_truth.json --out-dir results/hard --skip-match
```

Run all matching sets:

```bash
python -m scripts.evaluate --match-files data/match_cases.csv data/match_cases_hard.csv data/match_cases_independent.csv
```

### Results

Clean set: 30 synthetic single-column licenses. Hard set: 18 simulated phone photos across 3 layouts (6 each), with perspective, 3/6 per layout heavier tilt/glare, shadows, blur, noise, and JPEG artifacts.

| Metric | Result |
| --- | --- |
| Clean 30, first try: 5 core fields | 96.7% per field (29/30; 95% CI 83.3–99.4%) |
| Clean 30, first try: fully correct images | 96.7% (29/30) |
| Clean 30, after one retry of an empty result | 100% all fields (30/30; `expiry_date` 10/10 where present) |
| Silent errors, clean first try / after retry | 0/30 (0.0%, 95% CI 0.0–11.4%) |
| Silent errors, clean + hard first try | 0/48 (0.0%, 95% CI 0.0–7.4%) |
| Hard 18, first try: all fields | 100% (18/18; 95% CI 82.4–100%; `expiry_date` 9/9) |
| Hard 18 silent errors | 0/18 (0.0%, 95% CI 0.0–17.6%) |
| Extraction latency, clean 30 first attempts: p50 / p95 | 2820 ms / 13,490 ms (one 19,082 ms outlier; excluding it p95 = 7,930 ms) |
| Extraction latency, hard 18 first attempts: p50 / p95 | 2233 ms / 3517 ms |
| Tokens, clean 30 first attempts: input / output | 34,276 / 3,454 |
| Tokens, hard 18 first attempts: input / output | 20,268 / 1,911 |
| Retry call tokens (`license_02.jpg`): input / output | 1,145 / 99 |
| Cost per document | $0 on free tier; paid cost not calculated for `gemini-3.5-flash-lite` (measured token counts shown above) |
| OCR clean 30, all six fields | fully correct 27/30 (90%); license number 29/30, issue date 29/30, address 27/30, pharmacy 30/30, responsible 30/30, `expiry_date` 10/10 |
| OCR hard 18, all six fields | fully correct 9/18 (50%); license number 13/18, pharmacy 13/18, address 14/18, responsible 13/18, issue date 14/18, `expiry_date` 8/9 |
| Matching, original 50 (tuning 25 / held-out 25) | 100% (50/50; 95% CI 92.9–100%), 0 wrong accepts (95% CI 0.0–7.1%) |
| Matching, hard 47 cases | 97.9% (46/47; 95% CI 88.9–99.6%), 0 wrong accepts (95% CI 0.0–7.6%) |
| Matching, independent 15 cases | 100% (15/15; 95% CI 79.6–100%), 0 wrong accepts (95% CI 0.0–20.4%) |
| Matching, all 112 cases | 99.1% (111/112; 95% CI 95.1–99.8%), 0 wrong accepts (95% CI 0.0–3.3%) |

- **OCR did not beat Gemini.** The earlier 28/30 (93.3%) figure was stale README text from before `license_24.jpg` was rescored after its transient API failure. The current CSV has 29/30 first-try images; the only failed image is `license_02.jpg`, which lost all six fields. OCR's 29/30 on license number and issue date comes from two different images (`license_04.jpg` number truncated to `1/...`; `license_07.jpg` date missing), so OCR does not have a higher full-image score. After the empty-result retry Gemini is 30/30.
- **Failure classification.** `license_24.jpg`'s earlier failure was a transient API error (503/504), not a model miss; 5xx/timeout retry now covers it. `license_02.jpg` was a model/server empty structured response: valid schema, empty strings, 415 output tokens, 19.1 s, finish reason `STOP` in 5 reruns. It was not a parsing error or an API exception; the all-blank retry recovers it.
- **Latency p95** is driven by that one 19,082 ms `license_02.jpg` call. Excluding it, p95 is 7,930 ms; the hard set's p95 is 3,517 ms. The outlier returned 415 output tokens vs 99–112 normally, and was not reproducible (5 reruns: 1.3–2.1 s). Treat it as server/model variance; the retry rule recovers it.
- **Hard photo results by layout (OCR):** simple 4/6 fully correct, certificate 4/6, table 1/6; heavy tilt/glare 3/9 vs normal 6/9. Gemini got all 18/18 on first try. This is the concrete reason to use an LLM: Tesseract plus label regex breaks on table layouts, glare, and tilted photos, while Gemini also reads Vietnamese names/addresses.
- **Validation still checks shape only.** A wrong but well-formatted license number or date passes `validate.py`; 0% silent errors is measured on 48 synthetic images (95% CI upper bound 7.4%), and only 19 images have an expiry date (0/19 silent errors, 95% CI 0.0–16.8%). A real registry/checksum would be required to catch valid-format wrong values.
- **Hard matching cases (47):** unit conversion 9/9, combinations 10/10, dosage forms 10/10, brands 17/18. The one failure is `glucophaj 500mg` (typo in brand `Glucophage`); brand aliases are exact-token only, so it returns `uncertain`. Combination queries must include every active strength; ambiguous dosage forms such as `voltaren 50mg` return `uncertain`.
- **Independent 15 matching cases** were written in a separate agent session that only saw `data/catalog.csv` and `data/brand_aliases.csv`, not the matcher code. It is independent of the code but not a second human author.
- `expiry_date` is reported only on the 10 clean / 9 hard licenses that have an expiry date.

The original matching threshold and margin were chosen on the first 25 cases in `data/match_cases.csv`; the second 25 cases were reported separately without retuning. The new hard and independent cases were not used to retune the threshold or margin.

## Failures found and changes made

1. **Matching threshold was too strict.** At the plan's default threshold of 75, typo and accent-free queries such as `AMOXICILIN 500mg`, `cetirizin 10mg`, `omeprazol 40mg`, and `amlodipin 5mg` scored 66–73 and returned `uncertain`. I tuned the threshold on the 25 tuning cases, picked 65 with margin 5, and did not change it after checking the held-out 25 cases.
2. **License generator assumed a Linux font path.** The original `/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf` path does not exist on Windows. `scripts/make_licenses.py` now chooses a Windows, macOS, or Linux Vietnamese-capable font and falls back to Pillow's default font. I opened generated images and confirmed Vietnamese accents render.
3. **Evaluation lost progress on Ctrl+C and retried quota errors.** Results were previously written only at the end, so an interrupt lost completed calls; a later version also marked failed files as done and kept calling after a daily quota error. The script now saves after every image, resumes only successful images, and stops immediately on 429 quota exhaustion. Transient 503/504 errors remain incomplete and are retried on the next run.
4. **Free-tier quota and transient API errors blocked the first full live run.** Many calls returned transient 503/504 errors, then the daily limit (20 requests/day for `gemini-3.5-flash-lite`) was exhausted. Later, `license_24.jpg` failed once and did not scan, but succeeded on retry; the failure was a transient API error, not the image. `license_02.jpg` returned all six fields empty on its first attempt (19,082 ms, 415 output tokens) and was fully flagged for review, with no silent error. One automatic retry returned all fields correctly (1,524 ms, 99 output tokens), and 5 further investigation runs all succeeded with finish reason `STOP` and 99 output tokens.
5. **The all-empty retry check missed empty strings.** The first empty result came back as empty strings rather than `None`. The retry now lives in `app/extract.py`, treats `None`, empty strings, and whitespace-only values as blank, and retries once for both the API and evaluation. `evaluate.py` keeps first-try and after-retry accuracy separate.
6. **Evaluation was too easy.** Added `scripts/make_hard_licenses.py` (3 layouts, simulated phone-photo effects) and extended `scripts/ocr_baseline.py` to all six fields. Gemini scored 18/18 on the hard set; OCR scored 9/18 fully correct. Added 47 hard matching cases and a 15-case independent set, plus Wilson 95% CIs in `scripts/evaluate.py`.
7. **Matching missed units, brands, combinations, and forms.** `app/match.py` now converts `g`/`mcg` to `mg`, expands `data/brand_aliases.csv`, requires all active strengths for combination products, and filters by dosage form. One hard case still fails: a typo in a brand name returns `uncertain`.
8. **Temporary API errors had no retry.** `app/extract.py` now retries 5xx/timeout errors twice with backoff (429 is left unretried so evaluation can stop). Tests cover transient retry, no retry on 429, 502 extraction errors, and 413 oversized uploads.

## Known limits

- All license images are synthetic; the hard set's tilt/glare/shadow is simulated in Pillow, not actual printed photos taken with a camera or phone.
- Only 10 of 30 clean and 9 of 18 hard licenses have an expiry date; expiry accuracy is reported on those only.
- The license number check `\d+/[A-ZĐ\-]+` fits the generated fake data only; real pharmacy license formats will need adjusting. Rules cannot detect a wrong but well-formatted number or date.
- 0% silent errors is measured on 48 images only (95% CI upper bound 7.4%); it is not proof of a 0% production rate.
- The catalog has 118 synthetic rows, not a real product database.
- Brand aliases are exact-token only; typos in brand names (e.g. `glucophaj`) return `uncertain`, not a match.
- Product matching can return `uncertain` for valid products when strength or dosage form is missing or ambiguous; this is intentional to avoid wrong matches.
- Matching accuracy is measured on 50 original + 47 hard + 15 independently written cases; the independent set was written by a separate agent session, not a second person.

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

The baseline parses all six fields from Tesseract text with deterministic label regexes. Run it on the clean or hard set:

```bash
python scripts/ocr_baseline.py
python scripts/ocr_baseline.py --licenses-dir data/hard_licenses --truth data/hard_truth.json --out results/ocr_hard.csv
```

## Docker

```bash
docker build -t pharmadoc .
docker run --env-file .env -p 8000:8000 pharmadoc
```

Then check `http://127.0.0.1:8000/health`. The image copies `data/catalog.csv` because matching needs it at startup.

## CV bullets

- Built a FastAPI service that extracts six fields from Vietnamese pharmacy license samples into schema-validated JSON: 96.7% per core field first try (29/30), 100% after one retry of an empty response, and 18/18 on a harder 3-layout simulated photo set where Tesseract OCR got 9/18; 0 silent errors across 48 images (95% CI 0–7.4%).
- Built product matching with unit conversion, brand aliases, combination-strength checks, and dosage-form filtering; 111/112 correct (99.1%) across original, hard, and independently written cases with 0 wrong accepts (95% CI 0–3.3%).
