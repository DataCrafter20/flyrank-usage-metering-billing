from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class GenerationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    prompt: str = Field(min_length=1, max_length=10_000)


class GenerationUsage(BaseModel):
    input_tokens: int
    cached_input_tokens: int
    output_tokens: int
    reasoning_tokens: int
    total_tokens: int


class GenerationResponse(BaseModel):
    event_id: UUID
    output: str
    plan: str
    usage: GenerationUsage
