"""Shared HTTP input contracts for the four engineering capabilities."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=500)


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    lines: list[str] = Field(min_length=2, max_length=12)

    @field_validator("lines")
    @classmethod
    def validate_lines(cls, lines):
        if any(not s.strip() or len(s) > 300 or s.splitlines() != [s] for s in lines):
            raise ValueError("Each statement must be a single nonempty line of at most 300 characters.")
        return lines


class ComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product: Literal["PX21", "RX42"]
    variant: Literal["base", "sport"]
    before: Literal["A", "B", "C"]
    after: Literal["A", "B", "C"]


class EvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=512, strict=True)
