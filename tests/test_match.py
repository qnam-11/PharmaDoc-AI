from app.match import match, strengths

def test_missing_strength_is_uncertain():
    assert match("paracetamol")["status"] == "uncertain"

def test_wrong_strength_is_never_offered():
    for c in match("paracetamol 250mg")["candidates"]:
        assert "500mg" not in c["name"]

def test_unit_conversion():
    assert strengths("0.5g") == strengths("500mg") == strengths("500000mcg")
    assert match("paracetamol 0.5g")["candidates"][0]["sku"] == "P001"

def test_combination_needs_all_strengths():
    combo = match("artemether lumefantrine 20mg 120mg")
    assert combo["status"] == "matched" and combo["candidates"][0]["sku"] == "P105"
    assert match("tenofovir 300mg")["status"] == "uncertain"

def test_brand_alias():
    r = match("hapacol 500mg")
    assert r["status"] == "matched" and r["candidates"][0]["sku"] == "P001"

def test_dosage_form():
    assert match("voltaren 50mg")["status"] == "uncertain"
    r = match("voltaren 50mg viên đặt hậu môn")
    assert r["status"] == "matched" and r["candidates"][0]["sku"] == "P114"
    assert match("paracetamol 500mg siro")["status"] == "uncertain"
