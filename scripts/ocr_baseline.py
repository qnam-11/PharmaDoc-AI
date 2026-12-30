import json, re
from pathlib import Path
import pytesseract
from PIL import Image

truth = json.loads(Path("data/truth.json").read_text(encoding="utf-8"))
hits = {"license_number": 0, "issue_date": 0}
for name, row in truth.items():
    text = pytesseract.image_to_string(Image.open(Path("data/licenses", name)), lang="vie")
    number = re.search(r"\d+/[A-ZĐ\-]+", text)
    day = re.search(r"(\d{2})/(\d{2})/(\d{4})", text)
    hits["license_number"] += bool(number) and number.group() == row["license_number"]
    hits["issue_date"] += bool(day) and f"{day[3]}-{day[2]}-{day[1]}" == row["issue_date"]
print({k: v / len(truth) for k, v in hits.items()})
