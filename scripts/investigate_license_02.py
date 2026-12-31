import json, os, time
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types
from app.extract import PROMPT
from app.schemas import License

load_dotenv()
OUT = Path("results/license_02_runs.json")
OUT.parent.mkdir(exist_ok=True)
image = Path("data/licenses/license_02.jpg").read_bytes()
model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
client = genai.Client(http_options=types.HttpOptions(timeout=60_000))
runs = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []

for i in range(len(runs) + 1, 6):
    if i > 1:
        time.sleep(7)
    start = time.perf_counter()
    res = client.models.generate_content(
        model=model,
        contents=[types.Part.from_bytes(data=image, mime_type="image/jpeg"), PROMPT],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=License,
        ),
    )
    ms = int((time.perf_counter() - start) * 1000)
    parsed = res.parsed.model_dump() if res.parsed else None
    candidates = res.candidates or []
    finish_reason = None
    if candidates and candidates[0].finish_reason is not None:
        fr = candidates[0].finish_reason
        finish_reason = getattr(fr, "value", None) or getattr(fr, "name", None) or str(fr)
    usage = res.usage_metadata
    record = {
        "run": i,
        "model": model,
        "latency_ms": ms,
        "parsed": parsed,
        "all_fields_none": bool(parsed) and all(v is None for v in parsed.values()),
        "finish_reason": finish_reason,
        "raw_response": res.model_dump(mode="json", exclude_none=False),
        "token_breakdown": usage.model_dump(mode="json", exclude_none=True) if usage else None,
    }
    runs.append(record)
    OUT.write_text(json.dumps(runs, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"run {i}: {ms} ms, finish={finish_reason}, all_null={record['all_fields_none']}, usage={record['token_breakdown']}")
