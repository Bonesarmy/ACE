"""Pydantic schemas for verified Demo API contracts (see /openapi.json)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=100)
    price: float = Field(ge=0)
    owner: str


class ItemPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[Item]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)


class TokenResponse(BaseModel):
    token: str = Field(min_length=10)
    token_type: str


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None
