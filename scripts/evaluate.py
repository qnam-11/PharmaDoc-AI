import argparse, json, os, statistics, time, unicodedata
from pathlib import Path
import pandas as pd
from app.extract import extract_license_attempts
from app.match import match
from app.validate import review_fields

if not os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY") == "your-key-here":
    raise SystemExit("Set a real GEMINI_API_KEY in .env before running the evaluation.")

ap = argparse.ArgumentParser()
ap.add_argument("--licenses-dir", default="data/licenses")
ap.add_argument("--truth", default="data/truth.json")
ap.add_argument("--out-dir", default="results")
ap.add_argument("--skip-match", action="store_true")
ap.add_argument("--match-files", nargs="*", default=None)
args = ap.parse_args()

def wilson(k, n, z=1.96):
    if not n:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    center = (p + z * z / (2 * n)) / d
    half = z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5 / d
    return max(0.0, center - half), min(1.0, center + half)

def clean(v):
    return None if v is None else " ".join(unicodedata.normalize("NFC", v).split()).lower()

def is_blank(value):
    return pd.isna(value) or not str(value).strip()

def add_rows(rows, name, expected, data, attempt):
    flagged = review_fields(data)
    for field, value in expected.items():
        got = getattr(data, field)
        ok = clean(got) == clean(value)
        rows.append({"file": name, "field": field, "attempt": attempt, "ok": ok,
                     "silent_error": not ok and field not in flagged,
                     "got": got, "expected": value})

def save_rows(rows):
    pd.DataFrame(rows).to_csv(EXTRACTION_CSV, index=False)

def print_accuracy(label, frame):
    print(label)
    for field in ["license_number", "pharmacy_name", "address",
                  "responsible_person", "issue_date"]:
        sub = frame[frame["field"] == field]
        if len(sub):
            k, n = int(sub["ok"].sum()), len(sub)
            sk, se_k = int(sub["silent_error"].sum()), len(sub)
            lo, hi = wilson(k, n)
            slo, shi = wilson(sk, se_k)
            print(f"  {field}: {k}/{n} ({k/n:.1%}, 95% CI {lo:.1%}-{hi:.1%}), "
                  f"silent_error={sk}/{se_k} ({sk/se_k:.1%}, 95% CI {slo:.1%}-{shi:.1%})")
    expiry = frame[(frame["field"] == "expiry_date") & frame["expected"].notna()]
    if len(expiry):
        k, n = int(expiry["ok"].sum()), len(expiry)
        sk, se_k = int(expiry["silent_error"].sum()), len(expiry)
        lo, hi = wilson(k, n)
        slo, shi = wilson(sk, se_k)
        print(f"  expiry_date (only {n} licenses have one): {k}/{n} ({k/n:.1%}, "
              f"95% CI {lo:.1%}-{hi:.1%}), silent_error={sk}/{se_k} "
              f"({sk/se_k:.1%}, 95% CI {slo:.1%}-{shi:.1%})")

RESULTS = Path(args.out_dir)
EXTRACTION_CSV = RESULTS / "extraction.csv"
META_JSON = RESULTS / "extraction_meta.json"
RETRY_META_JSON = RESULTS / "extraction_retry_meta.json"
RESULTS.mkdir(exist_ok=True)

truth = json.loads(Path(args.truth).read_text(encoding="utf-8"))
meta = json.loads(META_JSON.read_text(encoding="utf-8")) if META_JSON.exists() else {}
retry_meta = json.loads(RETRY_META_JSON.read_text(encoding="utf-8")) if RETRY_META_JSON.exists() else {}
done = set(meta) & set(truth)
if EXTRACTION_CSV.exists():
    existing = pd.read_csv(EXTRACTION_CSV)
    if "attempt" not in existing.columns:
        existing["attempt"] = 1
    rows = existing[existing["file"].isin(done)].to_dict("records")
else:
    rows = []
if done:
    print(f"Resuming: {len(done)}/{len(truth)} images already done")

# First attempts for images that have not been run yet.
for name, expected in truth.items():
    if name in done:
        continue
    image = Path(args.licenses_dir, name).read_bytes()
    try:
        time.sleep(7)  # stay under free-tier rate limits; raise it if you see error 429
        attempts = extract_license_attempts(image, "image/jpeg")
    except KeyboardInterrupt:
        print("\nInterrupted; progress saved. Rerun to resume.")
        raise SystemExit(130)
    except Exception as error:
        print(name, "failed:", error)
        if "RESOURCE_EXHAUSTED" in str(error) or "429" in str(error):
            if rows:
                save_rows(rows)
            print("Rate quota exhausted; stopping. Progress saved; rerun later to resume.")
            break
        rows += [{"file": name, "field": f, "attempt": 1, "ok": False, "silent_error": False,
                  "got": None, "expected": v} for f, v in expected.items()]
        save_rows(rows)
        continue
    data, ms, tin, tout = attempts[0]
    meta[name] = {"ms": ms, "input_tokens": tin, "output_tokens": tout}
    META_JSON.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    add_rows(rows, name, expected, data, 1)
    save_rows(rows)
    if len(attempts) > 1:
        data2, ms2, tin2, tout2 = attempts[1]
        retry_meta[name] = {"ms": ms2, "input_tokens": tin2, "output_tokens": tout2}
        RETRY_META_JSON.write_text(json.dumps(retry_meta, indent=2), encoding="utf-8")
        add_rows(rows, name, expected, data2, 2)
        save_rows(rows)
        print(f"{name} retry done ({ms2} ms)")
    done.add(name)
    print(f"{name} done ({ms} ms, {len(done)}/{len(truth)})")

df = pd.DataFrame(rows)
first = df[df["attempt"] == 1] if len(df) else df
retried_files = set(df.loc[df["attempt"] == 2, "file"]) if len(df) else set()
final = pd.concat([
    first[~first["file"].isin(retried_files)],
    df[df["attempt"] == 2],
]) if len(df) else df
if len(df):
    print_accuracy(f"First-try accuracy (all {len(truth)} first attempts):", first)
    print_accuracy("After-retry accuracy (retried empty results once):", final)
    review = []
    for name in truth:
        sub = final[final["file"] == name]
        if len(sub) and all(is_blank(r.get("got")) for r in sub.to_dict("records")):
            review.append(name)
    (RESULTS / "review_queue.json").write_text(json.dumps(review, indent=2), encoding="utf-8")
    print("Needs human review (still all-null after retry):", review)

times = [m["ms"] for m in meta.values()]
tokens_in = sum(m["input_tokens"] for m in meta.values())
tokens_out = sum(m["output_tokens"] for m in meta.values())
print("completed first attempts:", len(meta), "of", len(truth), "| incomplete/failed:", len(truth) - len(meta))
if retry_meta:
    print("retry calls:", len(retry_meta),
          "| retry tokens in/out:",
          sum(m["input_tokens"] for m in retry_meta.values()),
          sum(m["output_tokens"] for m in retry_meta.values()))
if len(times) > 1:
    print("p50 ms:", statistics.median(times), "p95 ms:", statistics.quantiles(times, n=20)[-1])
print("tokens in/out:", tokens_in, tokens_out)

if not args.skip_match:
    for path in args.match_files or ["data/match_cases.csv"]:
        cases = pd.read_csv(path).fillna("")
        correct = wrong_accept = 0
        per_cat = {}
        for c in cases.itertuples():
            r = match(c.query)
            got = r["candidates"][0]["sku"] if r["status"] == "matched" else ""
            ok = got == c.expected_sku
            wrong = bool(got) and not ok
            correct += ok
            wrong_accept += wrong
            cat = getattr(c, "category", "all")
            per_cat.setdefault(cat, [0, 0, 0])
            per_cat[cat][0] += ok
            per_cat[cat][1] += 1
            per_cat[cat][2] += wrong
        n = len(cases)
        lo, hi = wilson(correct, n)
        wlo, whi = wilson(wrong_accept, n)
        print(f"match {Path(path).name}: accuracy {correct}/{n} ({correct/n:.1%}, "
              f"95% CI {lo:.1%}-{hi:.1%}); wrong accepts {wrong_accept} "
              f"(95% CI {wlo:.1%}-{whi:.1%})")
        if "category" in cases.columns:
            for cat, (k, total, wrong) in per_cat.items():
                print(f"  {cat}: {k}/{total}, wrong accepts {wrong}")
