from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.schemas import (
    AnalysisResponse,
    CompactSentimentResponse,
    DashboardSummaryResponse,
    EngagementResponse,
    HashtagRecommendationRequest,
    HashtagRecommendationResponse,
    HealthResponse,
    PostAnalysisRequest,
    SentimentResponse,
    TextFeaturesResponse,
)
from backend.services import (
    DashboardService,
    EngagementService,
    HashtagRecommendationService,
    SentimentService,
    TextFeatureService,
)


app = FastAPI(
    title="Social Media Intelligence API",
    version="1.0.0",
    description="FastAPI gateway for sentiment, engagement, and hashtag recommendations.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

text_service = TextFeatureService()
sentiment_service = SentimentService()
engagement_service = EngagementService()
hashtag_service = HashtagRecommendationService()
dashboard_service = DashboardService()


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        service="social-media-intelligence-api",
    )


@app.post("/api/v1/preprocess", response_model=TextFeaturesResponse)
def preprocess_post(request: PostAnalysisRequest) -> TextFeaturesResponse:
    features = text_service.build_features(request.raw_text)
    return TextFeaturesResponse(**features)


@app.post("/api/v1/sentiment", response_model=SentimentResponse)
def predict_sentiment(request: PostAnalysisRequest) -> SentimentResponse:
    features = text_service.build_features(request.raw_text)
    sentiment = sentiment_service.predict(features["cleaned_text"])
    return SentimentResponse(**sentiment)


@app.post("/api/v1/engagement", response_model=EngagementResponse)
def predict_engagement(request: PostAnalysisRequest) -> EngagementResponse:
    features = text_service.build_features(request.raw_text)
    sentiment = sentiment_service.predict(features["cleaned_text"])

    engagement = engagement_service.predict(
        platform=request.platform,
        language=request.language,
        country=request.country,
        author_followers=request.author_followers,
        created_at=request.created_at,
        latitude=request.latitude,
        longitude=request.longitude,
        text_features=features,
        sentiment=sentiment,
    )

    return EngagementResponse(**engagement)


@app.post(
    "/api/v1/hashtags/recommend",
    response_model=HashtagRecommendationResponse,
)
def recommend_hashtags(
    request: HashtagRecommendationRequest,
) -> HashtagRecommendationResponse:
    recommendations = hashtag_service.recommend(
        platform=request.platform,
        current_hashtags=request.current_hashtags,
        limit=request.limit,
    )

    return HashtagRecommendationResponse(
        platform=request.platform,
        current_hashtags=request.current_hashtags,
        recommended_hashtags=recommendations,
    )


@app.post("/api/v1/analyze", response_model=AnalysisResponse)
def analyze_post(request: PostAnalysisRequest) -> AnalysisResponse:
    features = text_service.build_features(request.raw_text)
    sentiment = sentiment_service.predict(features["cleaned_text"])

    engagement = engagement_service.predict(
        platform=request.platform,
        language=request.language,
        country=request.country,
        author_followers=request.author_followers,
        created_at=request.created_at,
        latitude=request.latitude,
        longitude=request.longitude,
        text_features=features,
        sentiment=sentiment,
    )

    recommended_hashtags = hashtag_service.recommend(
        platform=request.platform,
        current_hashtags=features["hashtags"],
        limit=10,
    )

    return AnalysisResponse(
        cleaned_text=features["cleaned_text"],
        sentiment=CompactSentimentResponse(
            label=sentiment["predicted_sentiment"],
            confidence=sentiment["confidence_score"],
        ),
        engagement=EngagementResponse(**engagement),
        recommended_hashtags=recommended_hashtags,
    )


@app.get("/api/v1/dashboard/summary", response_model=DashboardSummaryResponse)
def dashboard_summary() -> DashboardSummaryResponse:
    return DashboardSummaryResponse(**dashboard_service.summary())
