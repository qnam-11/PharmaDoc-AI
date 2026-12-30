import json, os, statistics, time, unicodedata
from pathlib import Path
import pandas as pd
from app.extract import extract_license
from app.match import match
from app.validate import review_fields

if not os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY") == "your-key-here":
    raise SystemExit("Set a real GEMINI_API_KEY in .env before running the evaluation.")

def clean(v):
    return None if v is None else " ".join(unicodedata.normalize("NFC", v).split()).lower()

RESULTS = Path("results")
EXTRACTION_CSV = RESULTS / "extraction.csv"
META_JSON = RESULTS / "extraction_meta.json"
RESULTS.mkdir(exist_ok=True)

truth = json.loads(Path("data/truth.json").read_text(encoding="utf-8"))
meta = json.loads(META_JSON.read_text(encoding="utf-8")) if META_JSON.exists() else {}
done = set(meta) & set(truth)
if EXTRACTION_CSV.exists():
    existing = pd.read_csv(EXTRACTION_CSV)
    rows = existing[existing["file"].isin(done)].to_dict("records")
else:
    rows = []
if done:
    print(f"Resuming: {len(done)}/{len(truth)} images already done")

for name, expected in truth.items():
    if name in done:
        continue
    image = Path("data/licenses", name).read_bytes()
    try:
        time.sleep(7)  # stay under free-tier rate limits; raise it if you see error 429
        data, ms, tin, tout = extract_license(image, "image/jpeg")
    except KeyboardInterrupt:
        print("\nInterrupted; progress saved. Rerun to resume.")
        raise SystemExit(130)
    except Exception as error:
        print(name, "failed:", error)
        if "RESOURCE_EXHAUSTED" in str(error) or "429" in str(error):
            if rows:
                pd.DataFrame(rows).to_csv(EXTRACTION_CSV, index=False)
            print("Rate quota exhausted; stopping. Progress saved; rerun later to resume.")
            break
        rows += [{"file": name, "field": f, "ok": False, "silent_error": False,
                  "got": None, "expected": v} for f, v in expected.items()]
        pd.DataFrame(rows).to_csv(EXTRACTION_CSV, index=False)
        continue
    meta[name] = {"ms": ms, "input_tokens": tin, "output_tokens": tout}
    META_JSON.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    flagged = review_fields(data)
    for field, value in expected.items():
        ok = clean(getattr(data, field)) == clean(value)
        rows.append({"file": name, "field": field, "ok": ok,
                     "silent_error": not ok and field not in flagged,
                     "got": getattr(data, field), "expected": value})
    pd.DataFrame(rows).to_csv(EXTRACTION_CSV, index=False)
    done.add(name)
    print(f"{name} done ({ms} ms, {len(done)}/{len(truth)})")

df = pd.DataFrame(rows)
if len(df):
    print(df.groupby("field")[["ok", "silent_error"]].mean())
times = [m["ms"] for m in meta.values()]
tokens_in = sum(m["input_tokens"] for m in meta.values())
tokens_out = sum(m["output_tokens"] for m in meta.values())
print("completed calls:", len(meta), "of", len(truth), "| incomplete/failed:", len(truth) - len(meta))
if len(times) > 1:
    print("p50 ms:", statistics.median(times), "p95 ms:", statistics.quantiles(times, n=20)[-1])
print("tokens in/out:", tokens_in, tokens_out)

cases = pd.read_csv("data/match_cases.csv").fillna("")
correct = wrong_accept = 0
for c in cases.itertuples():
    r = match(c.query)
    got = r["candidates"][0]["sku"] if r["status"] == "matched" else ""
    correct += got == c.expected_sku
    wrong_accept += bool(got) and got != c.expected_sku
print("match accuracy:", correct / len(cases), "wrong accepts:", wrong_accept)
