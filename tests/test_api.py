from fastapi.testclient import TestClient
import app.extract as extract_module
import app.main as main
from app.schemas import License

client = TestClient(main.app)

def test_rejects_text_file():
    r = client.post("/licenses/extract", files={"file": ("a.txt", b"hi", "text/plain")})
    assert r.status_code == 415

def test_extract_without_calling_the_api(monkeypatch):
    empty = License(**{name: None for name in License.model_fields})
    monkeypatch.setattr(main, "extract_license", lambda image, mime: (empty, 1, 0, 0))
    r = client.post("/licenses/extract", files={"file": ("a.jpg", b"x", "image/jpeg")})
    assert r.status_code == 200
    assert "license_number" in r.json()["needs_review"]

def test_api_retries_empty_response(monkeypatch):
    empty = License(**{name: "" for name in License.model_fields})
    good = License(
        license_number="123/DKKDD-HCM",
        pharmacy_name="A",
        address="B",
        responsible_person="C",
        issue_date="2025-01-01",
        expiry_date=None,
    )
    calls = []

    def fake_call(image, mime):
        calls.append(1)
        return (empty if len(calls) == 1 else good), 10, 2, 1

    monkeypatch.setattr(extract_module, "_call_once", fake_call)
    r = client.post("/licenses/extract", files={"file": ("a.jpg", b"x", "image/jpeg")})
    assert r.status_code == 200
    assert len(calls) == 2
    assert r.json()["data"]["license_number"] == "123/DKKDD-HCM"
    assert r.json()["latency_ms"] == 20
    assert r.json()["input_tokens"] == 4
    assert r.json()["output_tokens"] == 2

class TransientError(Exception):
    code = 503

def test_transient_error_is_retried(monkeypatch):
    good = License(
        license_number="123/DKKDD-HCM", pharmacy_name="A", address="B",
        responsible_person="C", issue_date="2025-01-01", expiry_date=None,
    )
    calls = []
    monkeypatch.setattr(extract_module, "RETRY_DELAY_S", 0)

    def fake_call(image, mime):
        calls.append(1)
        if len(calls) == 1:
            raise TransientError("temporary")
        return good, 10, 2, 1

    monkeypatch.setattr(extract_module, "_call_once", fake_call)
    r = client.post("/licenses/extract", files={"file": ("a.jpg", b"x", "image/jpeg")})
    assert r.status_code == 200
    assert len(calls) == 2
    assert r.json()["data"]["license_number"] == "123/DKKDD-HCM"

class QuotaError(Exception):
    code = 429

def test_quota_error_is_not_retried(monkeypatch):
    calls = []

    def fake_call(image, mime):
        calls.append(1)
        raise QuotaError("quota")

    monkeypatch.setattr(extract_module, "_call_once", fake_call)
    r = client.post("/licenses/extract", files={"file": ("a.jpg", b"x", "image/jpeg")})
    assert r.status_code == 502
    assert len(calls) == 1

def test_extraction_failure_returns_502(monkeypatch):
    def boom(image, mime):
        raise RuntimeError("bad")

    monkeypatch.setattr(main, "extract_license", boom)
    r = client.post("/licenses/extract", files={"file": ("a.jpg", b"x", "image/jpeg")})
    assert r.status_code == 502

def test_oversized_upload_returns_413():
    big = b"x" * (5 * 1024 * 1024 + 1)
    r = client.post("/licenses/extract", files={"file": ("big.jpg", big, "image/jpeg")})
    assert r.status_code == 413

def test_health():
    assert client.get("/health").json() == {"status": "ok"}

def test_match_endpoint():
    r = client.post("/products/match", json={"query": "paracetamol 500mg"})
    assert r.status_code == 200
    assert r.json()["status"] == "matched"
    assert r.json()["candidates"][0]["sku"] == "P001"

