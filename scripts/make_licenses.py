import json, random
from datetime import date, timedelta
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_CANDIDATES = [
    "C:/Windows/Fonts/arial.ttf",                        # Windows
    "/System/Library/Fonts/Supplemental/Arial.ttf",      # macOS
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",   # Linux
]
FONT = next((p for p in FONT_CANDIDATES if Path(p).exists()), None)
OUT = Path("data/licenses"); OUT.mkdir(parents=True, exist_ok=True)
random.seed(42)
truth = {}

for i in range(30):
    issued = date(2022, 1, 1) + timedelta(days=random.randint(0, 1500))
    row = {
        "license_number": f"{random.randint(100, 9999)}/DKKDD-HCM",
        "pharmacy_name": f"Nhà thuốc Mẫu {i + 1}",
        "address": f"{random.randint(1, 500)} Đường Thử Nghiệm, TP. Hồ Chí Minh",
        "responsible_person": random.choice(["Trần Thị A", "Lê Văn B", "Phạm Thị C"]),
        "issue_date": issued.isoformat(),
        "expiry_date": None,
    }
    if i % 3 == 0:
        row["expiry_date"] = (issued + timedelta(days=1825)).isoformat()

    img = Image.new("RGB", (1200, 850), "white")
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT, 30) if FONT else ImageFont.load_default(size=30)
    lines = [
        "SAMPLE - NOT A REAL DOCUMENT",
        "GIẤY CHỨNG NHẬN ĐỦ ĐIỀU KIỆN KINH DOANH DƯỢC",
        f"Số: {row['license_number']}",
        f"Tên cơ sở: {row['pharmacy_name']}",
        f"Địa chỉ: {row['address']}",
        f"Người chịu trách nhiệm chuyên môn: {row['responsible_person']}",
        f"Ngày cấp: {issued:%d/%m/%Y}",
    ]
    if row["expiry_date"]:
        lines.append(f"Có giá trị đến: {date.fromisoformat(row['expiry_date']):%d/%m/%Y}")
    for n, text in enumerate(lines):
        d.text((60, 60 + n * 80), text, font=f, fill="black")

    # Make 20 of the 30 harder to read
    if i % 3 == 1:
        img = img.rotate(random.uniform(-6, 6), expand=True, fillcolor="white")
    if i % 3 == 2:
        img = img.filter(ImageFilter.GaussianBlur(1.6))

    name = f"license_{i:02d}.jpg"
    img.save(OUT / name, quality=80)
    truth[name] = row

Path("data/truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
