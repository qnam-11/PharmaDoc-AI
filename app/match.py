import re, unicodedata
from decimal import Decimal
import pandas as pd
from rapidfuzz import fuzz, process

def normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return " ".join(text.split())

MG_PER_UNIT = {"mg": Decimal("1"), "g": Decimal("1000"), "mcg": Decimal("0.001")}

def strengths(text: str) -> set[str]:
    out = set()
    for n, u in re.findall(r"(\d+(?:[.,]\d+)?)\s*(mg|mcg|g|ml|iu)\b", normalize(text)):
        value = Decimal(n.replace(",", "."))
        if u in MG_PER_UNIT:
            value *= MG_PER_UNIT[u]
            u = "mg"
        out.add(format(value.normalize(), "f") + u)
    return out

def mg_strengths(text: str) -> set[str]:
    return {s for s in strengths(text) if s.endswith("mg")}

catalog = pd.read_csv("data/catalog.csv")
choices = {row.sku: normalize(row.name) for row in catalog.itertuples()}
names = dict(zip(catalog.sku, catalog["name"]))
catalog_mg = {sku: mg_strengths(name) for sku, name in choices.items()}
brands = pd.read_csv("data/brand_aliases.csv")
ALIASES = sorted(
    ((normalize(row.brand), normalize(row.generic)) for row in brands.itertuples()),
    key=lambda pair: -len(pair[0]),
)

def form_of(text: str) -> str | None:
    text = normalize(text)
    for form, pattern in [
        ("suppository", r"\b(vien\s+dat|dat|hau\s+mon)\b"),
        ("capsule", r"\b(vien\s+nang|nang|capsule)\b"),
        ("solid", r"\b(vien|nen|tablet)\b"),
        ("liquid", r"\b(siro|sirup|hon\s+dich|dung\s+dich|uong)\b"),
        ("injection", r"\b(dich\s+truyen|truyen|tiem|ong)\b"),
        ("topical", r"\b(kem|gel|mo|boi)\b"),
        ("eye", r"\b(nho\s+mat|nho\s+tai)\b"),
        ("sachet", r"\b(goi|bot)\b"),
    ]:
        if re.search(pattern, text):
            return form
    return None

def expand_brands(text: str) -> str:
    text = normalize(text)
    for brand, generic in ALIASES:
        text = re.sub(rf"\b{re.escape(brand)}\b", generic, text)
    return text

def match(query: str, threshold: float = 65, margin: float = 5):
    text = expand_brands(query)
    wanted = strengths(text)
    wanted_form = form_of(text)
    pool = {}
    for k, v in choices.items():
        if wanted and wanted <= strengths(v):
            # A combination product needs every active strength in the query.
            if len(catalog_mg[k]) >= 2 and not catalog_mg[k] <= wanted:
                continue
            if wanted_form and form_of(v) != wanted_form:
                continue
            pool[k] = v
    hits = process.extract(text, pool, scorer=fuzz.token_set_ratio, limit=3)
    top = [{"sku": k, "name": names[k], "score": round(s, 1)} for _, s, k in hits]
    sure = (
        bool(wanted) and bool(top) and top[0]["score"] >= threshold
        and (len(top) == 1 or top[0]["score"] - top[1]["score"] >= margin)
    )
    return {"status": "matched" if sure else "uncertain", "candidates": top}
