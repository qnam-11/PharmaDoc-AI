import re
from datetime import date
from app.schemas import License

REQUIRED = ["license_number", "pharmacy_name", "address", "issue_date"]

def parse_date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None

def review_fields(lic: License, today: date | None = None) -> list[str]:
    today = today or date.today()
    bad = {f for f in REQUIRED if not getattr(lic, f)}
    if lic.license_number and not re.fullmatch(r"\d+/[A-ZĐ\-]+", lic.license_number):
        bad.add("license_number")
    issued, expiry = parse_date(lic.issue_date), parse_date(lic.expiry_date)
    if lic.issue_date and (issued is None or issued > today):
        bad.add("issue_date")
    if lic.expiry_date and (expiry is None or expiry < today or (issued and expiry <= issued)):
        bad.add("expiry_date")
    return sorted(bad)
