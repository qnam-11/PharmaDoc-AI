from pydantic import BaseModel

class License(BaseModel):
    license_number: str | None
    pharmacy_name: str | None
    address: str | None
    responsible_person: str | None
    issue_date: str | None   # YYYY-MM-DD
    expiry_date: str | None

class ExtractResponse(BaseModel):
    data: License
    needs_review: list[str]
    latency_ms: int
    input_tokens: int
    output_tokens: int
