from app.match import match

def test_missing_strength_is_uncertain():
    assert match("paracetamol")["status"] == "uncertain"

def test_wrong_strength_is_never_offered():
    for c in match("paracetamol 250mg")["candidates"]:
        assert "500mg" not in c["name"]
