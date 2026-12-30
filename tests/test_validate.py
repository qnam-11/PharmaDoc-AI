from datetime import date
from app.schemas import License
from app.validate import review_fields

GOOD = dict(license_number="123/DKKDD-HCM", pharmacy_name="A", address="B",
            responsible_person="C", issue_date="2024-01-01", expiry_date=None)

def test_good_license():
    assert review_fields(License(**GOOD), today=date(2026, 1, 1)) == []

def test_expired_license():
    lic = License(**{**GOOD, "expiry_date": "2025-01-01"})
    assert review_fields(lic, today=date(2026, 1, 1)) == ["expiry_date"]

def test_bad_number_and_dates_are_flagged():
    lic = License(**{**GOOD, "license_number": "abc", "issue_date": "2099-01-01",
                     "expiry_date": "2023-01-01"})
    assert review_fields(lic, today=date(2026, 1, 1)) == [
        "expiry_date", "issue_date", "license_number"]

