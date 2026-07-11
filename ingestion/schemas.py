from __future__ import annotations

import math
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from pipeline.text_processor import (
    calculate_uppercase_ratio,
    clean_social_text,
    count_emojis,
    extract_hashtags,
    extract_mentions,
    extract_meta_features,
)


class Platform(str, Enum):
    TWITTER = "twitter"
    LINKEDIN = "linkedin"
    REDDIT = "reddit"


# Backward-compatible alias for any older imports.
clean_text = clean_social_text


def _unique_lowercase(values: list[Any]) -> list[str]:
    unique_values: list[str] = []
    seen: set[str] = set()

    for value in values:
        normalized = str(value).strip().lstrip("#@").lower()

        if normalized and normalized not in seen:
            seen.add(normalized)
            unique_values.append(normalized)

    return unique_values


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None

    if isinstance(value, float) and math.isnan(value):
        return None

    text = str(value).strip()

    if not text or text.lower() in {"nan", "none", "null"}:
        return None

    return text


def _optional_integer(value: Any) -> int | None:
    text = _optional_text(value)

    if text is None:
        return None

    number = float(text)

    if not math.isfinite(number):
        return None

    if not number.is_integer():
        raise ValueError("value must be a whole number")

    return int(number)


class NormalizedPost(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_post_id: str
    platform: Platform
    entity: str | None = None
    author_handle: str | None = None
    author_followers: int | None = Field(default=None, ge=0)

    raw_text: str
    cleaned_text: str
    hashtags: list[str] = Field(default_factory=list)
    mentions: list[str] = Field(default_factory=list)

    char_count: int = Field(ge=0)
    uppercase_ratio: float = Field(ge=0, le=100)
    emoji_count: int = Field(ge=0)

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    likes: int = Field(default=0, ge=0)
    shares: int | None = Field(default=None, ge=0)
    comments: int = Field(default=0, ge=0)
    views: int | None = Field(default=None, ge=0)

    @model_validator(mode="before")
    @classmethod
    def derive_text_fields(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data

        values = dict(data)
        raw_text = values.get("raw_text")

        if raw_text is None:
            return values

        raw_text = str(raw_text)
        meta_features = extract_meta_features(raw_text)

        values["raw_text"] = raw_text
        values.setdefault("cleaned_text", clean_social_text(raw_text))
        values.setdefault("hashtags", extract_hashtags(raw_text))
        values.setdefault("mentions", extract_mentions(raw_text))
        values.setdefault("char_count", meta_features["char_count"])
        values.setdefault(
            "uppercase_ratio",
            meta_features["uppercase_ratio"],
        )
        values.setdefault("emoji_count", meta_features["emoji_count"])

        return values

    @field_validator("source_post_id", mode="before")
    @classmethod
    def normalize_source_post_id(cls, value: Any) -> str:
        text = _optional_text(value)

        if text is None:
            raise ValueError("source_post_id cannot be empty")

        return text

    @field_validator("platform", mode="before")
    @classmethod
    def normalize_platform(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower()

        return value

    @field_validator("entity", "author_handle", mode="before")
    @classmethod
    def normalize_optional_text(cls, value: Any) -> str | None:
        return _optional_text(value)

    @field_validator("author_followers", "shares", "views", mode="before")
    @classmethod
    def normalize_optional_counts(cls, value: Any) -> int | None:
        return _optional_integer(value)

    @field_validator("likes", "comments", mode="before")
    @classmethod
    def normalize_required_counts(cls, value: Any) -> int:
        normalized = _optional_integer(value)
        return 0 if normalized is None else normalized

    @field_validator("raw_text")
    @classmethod
    def validate_raw_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("raw_text cannot be empty")

        return value

    @field_validator("hashtags", "mentions", mode="before")
    @classmethod
    def normalize_metadata(cls, values: Any) -> list[str]:
        if values is None:
            return []

        if isinstance(values, str):
            values = [values]

        return _unique_lowercase(list(values))

    @field_validator("created_at")
    @classmethod
    def ensure_utc_datetime(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)

        return value.astimezone(timezone.utc)