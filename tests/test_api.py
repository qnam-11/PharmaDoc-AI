from fastapi.testclient import TestClient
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

def test_health():
    assert client.get("/health").json() == {"status": "ok"}

def test_match_endpoint():
    r = client.post("/products/match", json={"query": "paracetamol 500mg"})
    assert r.status_code == 200
    assert r.json()["status"] == "matched"
    assert r.json()["candidates"][0]["sku"] == "P001"

