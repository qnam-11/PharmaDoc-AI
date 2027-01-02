"""Deterministic Tesseract baseline for the six license fields."""
import argparse, json, re, shutil, unicodedata
from datetime import date
from pathlib import Path
import pandas as pd
import pytesseract
from PIL import Image

if not shutil.which("tesseract"):
    for candidate in [r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                      r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"]:
        if Path(candidate).exists():
            pytesseract.pytesseract.tesseract_cmd = candidate
            break

USER_TESSDATA = Path.home() / "tessdata"
CONFIG = f"--tessdata-dir {USER_TESSDATA.as_posix()}" if (USER_TESSDATA / "vie.traineddata").exists() else ""

LABELS = {
    "license_number": r"so(?:\s*giay\s*phep)?\s*:?",
    "pharmacy_name": r"ten\s*co\s*so\s*:?",
    "address": r"(?:dia\s*chi|dia\s*cl)\s*:?",
    "responsible_person": r"nguoi\s*chiu\s*trach\s*nhie(?:m(?:\s*chuyen\s*mon)?)\s*:?",
    "issue_date": r"ngay\s*cap\s*:?",
    "expiry_date": r"(?:co\s*gia\s*tri\s*den|ngay\s*het\s*han)\s*:?",
}
DATE = re.compile(r"(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})")
NUMBER = re.compile(r"\d+\s*/\s*[A-ZĐ][A-ZĐ\-]*")

def plain(text):
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")

def iso_date(text):
    m = DATE.search(text)
    if not m:
        return None
    try:
        return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
    except ValueError:
        return None

def field_from_lines(lines, label):
    for i, line in enumerate(lines):
        m = re.search(label, plain(line))
        if not m:
            continue
        rest = line[m.end():].strip(" :.-")
        if not rest:
            rest = next((x.strip() for x in lines[i + 1:]
                         if x.strip() and not any(re.search(l, plain(x)) for l in LABELS.values())), "")
        return rest
    return ""

def parse_fields(text):
    lines = [" ".join(x.split()) for x in text.splitlines() if x.strip()]
    out = {}
    m = NUMBER.search(text)
    out["license_number"] = re.sub(r"\s+", "", m.group()) if m else None
    for field in ["pharmacy_name", "address", "responsible_person"]:
        out[field] = field_from_lines(lines, LABELS[field]) or None
    out["issue_date"] = iso_date(field_from_lines(lines, LABELS["issue_date"]))
    out["expiry_date"] = iso_date(field_from_lines(lines, LABELS["expiry_date"]))
    return out

def clean(v):
    return None if v is None else " ".join(unicodedata.normalize("NFC", str(v)).split()).lower()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--licenses-dir", default="data/licenses")
    ap.add_argument("--truth", default="data/truth.json")
    ap.add_argument("--out", default="results/ocr_baseline.csv")
    args = ap.parse_args()
    truth = json.loads(Path(args.truth).read_text(encoding="utf-8"))
    fields = ["license_number", "pharmacy_name", "address",
              "responsible_person", "issue_date", "expiry_date"]
    rows = []
    for name, expected in truth.items():
        text = pytesseract.image_to_string(
            Image.open(Path(args.licenses_dir, name)), lang="vie", config=CONFIG
        )
        got = parse_fields(text)
        for field in fields:
            rows.append({"file": name, "field": field,
                         "ok": clean(got[field]) == clean(expected[field]),
                         "got": got[field], "expected": expected[field]})
    frame = pd.DataFrame(rows)
    Path(args.out).parent.mkdir(exist_ok=True)
    frame.to_csv(args.out, index=False)
    print(f"{len(truth)} images, {args.licenses_dir}")
    for field in fields:
        sub = frame[frame["field"] == field]
        if field == "expiry_date":
            sub = sub[sub["expected"].notna()]
        print(f"  {field}: {int(sub['ok'].sum())}/{len(sub)} ({sub['ok'].mean():.1%})")
    full = frame.groupby("file")["ok"].all()
    print(f"  fully correct images: {int(full.sum())}/{len(truth)} ({full.mean():.1%})")

if __name__ == "__main__":
    main()
