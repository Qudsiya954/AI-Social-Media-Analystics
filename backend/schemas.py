from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


PlatformName = Literal["twitter", "linkedin", "reddit"]


class PostAnalysisRequest(BaseModel):
    raw_text: str = Field(min_length=1)
    platform: PlatformName = "twitter"

    language: str = "en"
    country: str = "unknown"

    author_followers: int | None = None
    created_at: datetime | None = None

    latitude: float | None = None
    longitude: float | None = None


class SentimentResponse(BaseModel):
    predicted_sentiment: str
    confidence_score: float


class CompactSentimentResponse(BaseModel):
    label: str
    confidence: float


class EngagementResponse(BaseModel):
    predicted_likes: int
    predicted_shares: int


class HashtagRecommendationRequest(BaseModel):
    platform: PlatformName
    current_hashtags: list[str] = Field(default_factory=list)
    limit: int = Field(default=10, ge=1, le=50)


class HashtagRecommendationResponse(BaseModel):
    platform: PlatformName
    current_hashtags: list[str]
    recommended_hashtags: list[str]


class TextFeaturesResponse(BaseModel):
    cleaned_text: str
    char_count: int
    word_count: int
    avg_word_length: float
    uppercase_ratio: float
    emoji_count: int
    emoji_density: float
    hashtags: list[str]
    mentions: list[str]
    hashtag_count: int
    hashtag_density: float
    mention_count: int
    mention_density: float


class AnalysisResponse(BaseModel):
    cleaned_text: str
    sentiment: CompactSentimentResponse
    engagement: EngagementResponse
    recommended_hashtags: list[str]


class DashboardMetric(BaseModel):
    label: str
    value: int | float


class SentimentTrendPoint(BaseModel):
    date: str
    positive: int
    neutral: int
    negative: int


class PlatformEngagementMetric(BaseModel):
    platform: str
    avg_likes: float
    avg_shares: float


class ViralPostMetric(BaseModel):
    post_id: int
    platform: str
    raw_text: str
    likes: int
    shares: int
    sentiment: str | None = None


class DashboardSummaryResponse(BaseModel):
    total_posts: int
    total_likes: int
    total_shares: int
    total_recommendation_rules: int
    average_sentiment: str
    predicted_reach: int
    trending_platform: str | None = None
    top_hashtag: str | None = None
    platform_counts: list[DashboardMetric]
    sentiment_counts: list[DashboardMetric]
    sentiment_trend: list[SentimentTrendPoint]
    top_hashtags: list[DashboardMetric]
    recommendation_rule_counts: list[DashboardMetric]
    avg_engagement_by_platform: list[PlatformEngagementMetric]
    country_distribution: list[DashboardMetric]
    language_distribution: list[DashboardMetric]
    posting_hours: list[DashboardMetric]
    top_viral_posts: list[ViralPostMetric]


class HealthResponse(BaseModel):
    status: str
    service: str
