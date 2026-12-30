import logging
from fastapi import FastAPI, HTTPException, UploadFile
from pydantic import BaseModel, Field
from app.extract import extract_license
from app.match import match
from app.schemas import ExtractResponse
from app.validate import review_fields

app = FastAPI(title="PharmaDoc AI")
log = logging.getLogger("pharmadoc")
MAX_BYTES = 5 * 1024 * 1024

class MatchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=200)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/licenses/extract", response_model=ExtractResponse)
def extract(file: UploadFile):
    if file.content_type not in {"image/jpeg", "image/png"}:
        raise HTTPException(415, "Send a JPEG or PNG")
    image = file.file.read(MAX_BYTES + 1)
    if len(image) > MAX_BYTES:
        raise HTTPException(413, "File is larger than 5 MB")
    try:
        data, ms, tin, tout = extract_license(image, file.content_type)
    except Exception as error:
        log.error("Extraction failed: %s", type(error).__name__)
        raise HTTPException(502, "Extraction failed")
    return ExtractResponse(data=data, needs_review=review_fields(data),
                           latency_ms=ms, input_tokens=tin, output_tokens=tout)

@app.post("/products/match")
def match_product(req: MatchRequest):
    return match(req.query)
