"""Generate 18 harder fake licenses in 3 layouts, warped to look like phone photos.

No printer or camera is used: perspective, shadow, glare, blur, noise and JPEG
compression are simulated in Pillow. Every page is marked SAMPLE.
"""
import json, math, random
from datetime import date, timedelta
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONTS = {
    "sans": "C:/Windows/Fonts/arial.ttf",
    "sans_bold": "C:/Windows/Fonts/arialbd.ttf",
    "serif": "C:/Windows/Fonts/times.ttf",
    "serif_bold": "C:/Windows/Fonts/timesbd.ttf",
}
FALLBACK = ["/System/Library/Fonts/Supplemental/Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
def font(name, size):
    path = FONTS.get(name, FONTS["sans"])
    if not Path(path).exists():
        path = next((p for p in FALLBACK if Path(p).exists()), None)
    return ImageFont.truetype(path, size) if path else ImageFont.load_default(size=size)

OUT = Path("data/hard_licenses")
OUT.mkdir(parents=True, exist_ok=True)
rng = random.Random(2027)
PAGE = (1000, 1400)

def fmt_dmy(iso):
    return f"{date.fromisoformat(iso):%d/%m/%Y}"

def layout_simple(row):
    img = Image.new("RGB", PAGE, (250, 248, 242))
    d = ImageDraw.Draw(img)
    f1, f2 = font("sans_bold", 30), font("sans", 28)
    d.text((600, 60), "SAMPLE - NOT A REAL DOCUMENT", font=font("sans", 18), fill=(150, 40, 40))
    d.text((80, 130), "GIẤY CHỨNG NHẬN ĐỦ ĐIỀU KIỆN", font=f1, fill="black")
    d.text((80, 175), "KINH DOANH DƯỢC", font=f1, fill="black")
    lines = [
        f"Số: {row['license_number']}",
        f"Tên cơ sở: {row['pharmacy_name']}",
        f"Địa chỉ: {row['address']}",
        f"Người chịu trách nhiệm chuyên môn: {row['responsible_person']}",
        f"Ngày cấp: {fmt_dmy(row['issue_date'])}",
    ]
    if row["expiry_date"]:
        lines.append(f"Có giá trị đến: {fmt_dmy(row['expiry_date'])}")
    for n, text in enumerate(lines):
        d.text((80, 300 + n * 110), text, font=f2, fill="black")
    return img

def layout_certificate(row):
    img = Image.new("RGB", PAGE, (255, 252, 240))
    d = ImageDraw.Draw(img)
    d.rectangle((40, 40, 960, 1360), outline=(30, 70, 130), width=8)
    d.rectangle((58, 58, 942, 1342), outline=(30, 70, 130), width=2)
    d.text((80, 90), "SAMPLE - NOT A REAL DOCUMENT", font=font("serif", 20), fill=(150, 40, 40))
    title = font("serif_bold", 38)
    d.text((230, 160), "CHỨNG NHẬN ĐỦ ĐIỀU KIỆN", font=title, fill=(20, 40, 90))
    d.text((300, 215), "HOẠT ĐỘNG DƯỢC", font=title, fill=(20, 40, 90))
    d.text((80, 320), f"Số giấy phép: {row['license_number']}", font=font("serif_bold", 30), fill="black")
    rows = [
        ("Tên cơ sở", row["pharmacy_name"]),
        ("Địa chỉ", row["address"]),
        ("Người chịu trách nhiệm chuyên môn", row["responsible_person"]),
        ("Ngày cấp", fmt_dmy(row["issue_date"])),
    ]
    if row["expiry_date"]:
        rows.append(("Ngày hết hạn", fmt_dmy(row["expiry_date"])))
    y = 420
    f = font("serif", 29)
    for label, value in rows:
        d.text((80, y), f"{label}:", font=font("serif_bold", 28), fill=(20, 40, 90))
        d.text((100, y + 48), value, font=f, fill="black")
        y += 155
    d.line((560, 1230, 900, 1230), fill="black", width=2)
    d.text((640, 1245), "Ký tên", font=font("serif", 24), fill="black")
    return img

def layout_table(row):
    img = Image.new("RGB", PAGE, (245, 247, 250))
    d = ImageDraw.Draw(img)
    d.text((80, 55), "SAMPLE - NOT A REAL DOCUMENT", font=font("sans_bold", 20), fill=(160, 40, 40))
    d.text((70, 110), "GIẤY PHÉP KINH DOANH DƯỢC", font=font("sans_bold", 34), fill="black")
    rows = [("Số giấy phép", row["license_number"]),
            ("Tên cơ sở", row["pharmacy_name"]),
            ("Địa chỉ", row["address"]),
            ("Người chịu trách nhiệm", row["responsible_person"]),
            ("Ngày cấp", fmt_dmy(row["issue_date"]))]
    if row["expiry_date"]:
        rows.append(("Có giá trị đến", fmt_dmy(row["expiry_date"])))
    top, row_h = 210, 155
    for n, (label, value) in enumerate(rows):
        y = top + n * row_h
        d.rectangle((70, y, 930, y + row_h), outline=(70, 70, 80), width=3)
        d.line((390, y, 390, y + row_h), fill=(70, 70, 80), width=2)
        d.text((84, y + 50), label, font=font("sans_bold", 22), fill=(20, 20, 20))
        d.text((406, y + 48), value, font=font("sans", 25), fill="black")
    return img

LAYOUTS = [("simple", layout_simple), ("certificate", layout_certificate), ("table", layout_table)]

def perspective_coeffs(dst, src):
    # PIL PERSPECTIVE maps output (canvas) points to source (page) points.
    matrix, rhs = [], []
    for (x, y), (u, v) in zip(dst, src):
        matrix.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rhs.append(u)
        matrix.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        rhs.append(v)
    return tuple(np.linalg.solve(np.array(matrix, dtype=float), np.array(rhs, dtype=float)))

def photograph(page, rng, heavy):
    W, H = 1400, 1800
    # Desk background with a subtle gradient.
    yy = np.linspace(0, 1, H)[:, None]
    xx = np.linspace(0, 1, W)[None, :]
    base = np.zeros((H, W, 3), dtype=np.float32)
    tone = 105 + 25 * xx + 15 * yy
    base[..., 0], base[..., 1], base[..., 2] = tone, tone * 0.95, tone * 0.90
    background = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB")

    pw, ph = page.size
    margin = 120 if heavy else 170
    jitter = lambda: rng.randint(-55, 55) if heavy else rng.randint(-25, 25)
    dst = [(margin + jitter(), margin + jitter()),
           (W - margin + jitter(), margin + jitter()),
           (W - margin + jitter(), H - margin + jitter()),
           (margin + jitter(), H - margin + jitter())]
    src = [(0, 0), (pw, 0), (pw, ph), (0, ph)]
    coeffs = perspective_coeffs(dst, src)
    warped = page.transform((W, H), Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC,
                            fillcolor=(0, 0, 0))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(dst, fill=255)
    arr = np.array(background, dtype=np.float32)
    page_arr = np.array(warped, dtype=np.float32)
    m = (np.array(mask, dtype=np.float32) / 255.0)[..., None]

    # Soft drop shadow offset from the page.
    shadow_mask = mask.filter(ImageFilter.GaussianBlur(22))
    shadow = np.array(shadow_mask, dtype=np.float32) / 255.0
    arr *= (1 - (0.35 if heavy else 0.22) * np.roll(shadow, (18, 14), axis=(0, 1))[..., None])
    arr = arr * (1 - m) + page_arr * m

    # Directional shadow across part of the page.
    if heavy or rng.random() < 0.7:
        sy = rng.uniform(0.15, 0.85) * H
        sx = rng.uniform(0.0, 0.45) * W
        span = rng.uniform(350, 650)
        angle = rng.uniform(-0.7, 0.7)
        Y, X = np.mgrid[0:H, 0:W]
        dist = (X - sx) * math.cos(angle) + (Y - sy) * math.sin(angle)
        factor = 1 - 0.42 * (1 / (1 + np.exp(-dist / span * 6)))
        arr *= factor[..., None]

    # Bright glare blob; some images get a stronger glare.
    gx, gy = rng.uniform(0.25, 0.75) * W, rng.uniform(0.2, 0.8) * H
    rx, ry = rng.uniform(120, 260) * (1.4 if heavy else 1.0), rng.uniform(90, 180)
    Y, X = np.mgrid[0:H, 0:W]
    glow = np.exp(-(((X - gx) / rx) ** 2 + ((Y - gy) / ry) ** 2) * 2.2)
    strength = 0.55 if heavy else 0.35
    arr = arr * (1 - 0.25 * glow[..., None]) + 255 * strength * glow[..., None]

    # Sensor noise and slight lens softness.
    arr += np.random.default_rng(rng.randint(0, 10**6)).normal(0, 5.5 if heavy else 3.5, arr.shape)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    img = img.filter(ImageFilter.GaussianBlur(1.1 if heavy else 0.7))
    return img

truth, conditions = {}, {}
for i in range(18):
    issued = date(2022, 1, 1) + timedelta(days=rng.randint(0, 1500))
    row = {
        "license_number": f"{rng.randint(100, 9999)}/DKKDD-HCM",
        "pharmacy_name": f"Nhà thuốc Mẫu {i + 1}",
        "address": f"{rng.randint(1, 500)} Đường Thử Nghiệm, TP. Hồ Chí Minh",
        "responsible_person": rng.choice(["Trần Thị A", "Lê Văn B", "Phạm Thị C"]),
        "issue_date": issued.isoformat(),
        "expiry_date": (issued + timedelta(days=1825)).isoformat() if i % 2 == 0 else None,
    }
    layout_name, draw_layout = LAYOUTS[i % 3]
    heavy = (i // 3) % 2 == 1  # 3 of 6 images per layout get steeper tilt/glare
    photo = photograph(draw_layout(row), rng, heavy)
    name = f"hard_{i:02d}.jpg"
    photo.save(OUT / name, quality=78 if heavy else 84)
    truth[name] = row
    conditions[name] = {"layout": layout_name, "heavy_glare_tilt": heavy}

Path("data/hard_truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
Path("data/hard_conditions.json").write_text(json.dumps(conditions, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"Wrote {len(truth)} images to {OUT}")
