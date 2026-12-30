import re, unicodedata
import pandas as pd
from rapidfuzz import fuzz, process

def normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return " ".join(text.split())

def strengths(text: str) -> set[str]:
    found = re.findall(r"(\d+(?:[.,]\d+)?)\s*(mg|mcg|g|ml|iu)\b", normalize(text))
    return {f"{n.replace(',', '.')}{u}" for n, u in found}

catalog = pd.read_csv("data/catalog.csv")
choices = {row.sku: normalize(row.name) for row in catalog.itertuples()}
names = dict(zip(catalog.sku, catalog["name"]))

def match(query: str, threshold: float = 65, margin: float = 5):
    wanted = strengths(query)
    pool = {k: v for k, v in choices.items() if not wanted or wanted <= strengths(v)}
    hits = process.extract(normalize(query), pool, scorer=fuzz.token_set_ratio, limit=3)
    top = [{"sku": k, "name": names[k], "score": round(s, 1)} for _, s, k in hits]
    sure = (
        bool(wanted) and bool(top) and top[0]["score"] >= threshold
        and (len(top) == 1 or top[0]["score"] - top[1]["score"] >= margin)
    )
    return {"status": "matched" if sure else "uncertain", "candidates": top}
