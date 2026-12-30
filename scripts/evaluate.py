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

truth = json.loads(Path("data/truth.json").read_text(encoding="utf-8"))
rows, times, tokens_in, tokens_out, failed = [], [], 0, 0, 0
for name, expected in truth.items():
    image = Path("data/licenses", name).read_bytes()
    time.sleep(7)  # stay under free-tier rate limits; raise it if you see error 429
    try:
        data, ms, tin, tout = extract_license(image, "image/jpeg")
    except Exception as error:
        print(name, "failed:", error)
        failed += 1
        rows += [{"file": name, "field": f, "ok": False, "silent_error": False,
                  "got": None, "expected": v} for f, v in expected.items()]
        continue
    times.append(ms); tokens_in += tin; tokens_out += tout
    flagged = review_fields(data)
    for field, value in expected.items():
        ok = clean(getattr(data, field)) == clean(value)
        rows.append({"file": name, "field": field, "ok": ok,
                     "silent_error": not ok and field not in flagged,
                     "got": getattr(data, field), "expected": value})

df = pd.DataFrame(rows)
Path("results").mkdir(exist_ok=True)
df.to_csv("results/extraction.csv", index=False)
print(df.groupby("field")[["ok", "silent_error"]].mean())
print("failed calls:", failed)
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
