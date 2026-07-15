from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from transformers import pipeline

from database.connection import get_connection
from pipeline.text_processor import (
    clean_social_text,
    extract_hashtags,
    extract_mentions,
    extract_meta_features,
)


ROOT_DIR = Path(__file__).resolve().parents[1]

LIKES_MODEL_PATH = ROOT_DIR / "ml_models" / "likes_model.pkl"
SHARES_MODEL_PATH = ROOT_DIR / "ml_models" / "shares_model.pkl"
FEATURE_COLUMNS_PATH = ROOT_DIR / "ml_models" / "feature_columns.pkl"

SENTIMENT_MODEL_NAME = "cardiffnlp/twitter-roberta-base-sentiment-latest"


class TextFeatureService:
    @staticmethod
    def build_features(raw_text: str) -> dict[str, Any]:
        cleaned_text = clean_social_text(raw_text)
        meta_features = extract_meta_features(raw_text)

        hashtags = extract_hashtags(raw_text)
        mentions = extract_mentions(raw_text)

        words = cleaned_text.split()
        word_count = len(words)
        avg_word_length = (
            round(sum(len(word) for word in words) / word_count, 2)
            if word_count > 0
            else 0.0
        )

        char_count = int(meta_features["char_count"])

        hashtag_count = len(hashtags)
        mention_count = len(mentions)

        return {
            "cleaned_text": cleaned_text,
            "char_count": char_count,
            "word_count": word_count,
            "avg_word_length": avg_word_length,
            "uppercase_ratio": float(meta_features["uppercase_ratio"]),
            "emoji_count": int(meta_features["emoji_count"]),
            "emoji_density": float(meta_features["emoji_density"]),
            "hashtags": hashtags,
            "mentions": mentions,
            "hashtag_count": hashtag_count,
            "hashtag_density": (
                round(hashtag_count / char_count, 4)
                if char_count > 0
                else 0.0
            ),
            "mention_count": mention_count,
            "mention_density": (
                round(mention_count / char_count, 4)
                if char_count > 0
                else 0.0
            ),
        }


class SentimentService:
    def __init__(self) -> None:
        self._classifier = None

    def _load_classifier(self):
        if self._classifier is None:
            self._classifier = pipeline(
                task="sentiment-analysis",
                model=SENTIMENT_MODEL_NAME,
                tokenizer=SENTIMENT_MODEL_NAME,
            )

        return self._classifier

    def predict(self, cleaned_text: str) -> dict[str, Any]:
        classifier = self._load_classifier()
        result = classifier(cleaned_text[:512])[0]

        label = str(result["label"]).lower()
        score = float(result["score"])

        label_map = {
            "label_0": "negative",
            "label_1": "neutral",
            "label_2": "positive",
            "negative": "negative",
            "neutral": "neutral",
            "positive": "positive",
        }

        return {
            "predicted_sentiment": label_map.get(label, label),
            "confidence_score": round(score, 4),
        }


class EngagementService:
    def __init__(self) -> None:
        self.likes_model = joblib.load(LIKES_MODEL_PATH)
        self.shares_model = joblib.load(SHARES_MODEL_PATH)
        if FEATURE_COLUMNS_PATH.exists():
            self.feature_columns = joblib.load(FEATURE_COLUMNS_PATH)
        else:
            self.feature_columns = list(
                getattr(self.likes_model, "feature_names_in_", [])
           )

        if not self.feature_columns:
            raise RuntimeError(
                "likes_model.pkl does not expose feature_names_in_. "
                "Please provide feature_columns.pkl or retrain with a DataFrame."
            )

    def predict(
        self,
        *,
        platform: str,
        language: str,
        country: str,
        author_followers: int | None,
        created_at: datetime | None,
        latitude: float | None,
        longitude: float | None,
        text_features: dict[str, Any],
        sentiment: dict[str, Any],
    ) -> dict[str, int]:
        timestamp = created_at or datetime.now(timezone.utc)

        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)

        feature_row = {
            "language": language,
            "country": country,
            "platform": platform,
            "author_followers": author_followers or 0,
            "char_count": text_features["char_count"],
            "word_count": text_features["word_count"],
            "avg_word_length": text_features["avg_word_length"],
            "uppercase_ratio": text_features["uppercase_ratio"],
            "emoji_count": text_features["emoji_count"],
            "emoji_density": text_features["emoji_density"],
            "hashtag_count": text_features["hashtag_count"],
            "hashtag_density": text_features["hashtag_density"],
            "mention_count": text_features["mention_count"],
            "mention_density": text_features["mention_density"],
            "predicted_sentiment": sentiment["predicted_sentiment"],
            "confidence_score": sentiment["confidence_score"],
            "hour": timestamp.hour,
            "day_of_week": timestamp.weekday(),
            "month": timestamp.month,
            "is_weekend": int(timestamp.weekday() >= 5),
            "latitude": 0.0 if latitude is None else latitude,
            "longitude": 0.0 if longitude is None else longitude,
        }

        model_input = pd.DataFrame(
            [
                {
                    column: feature_row.get(column, 0)
                    for column in self.feature_columns
                }
            ]
        )

        predicted_likes = self.likes_model.predict(model_input)[0]
        predicted_shares = self.shares_model.predict(model_input)[0]

        return {
            "predicted_likes": _clean_prediction(predicted_likes),
            "predicted_shares": _clean_prediction(predicted_shares),
        }


class HashtagRecommendationService:
    def recommend(
        self,
        *,
        platform: str,
        current_hashtags: list[str],
        limit: int = 10,
    ) -> list[str]:
        cleaned_hashtags = [
            hashtag.strip().lower().lstrip("#")
            for hashtag in current_hashtags
            if hashtag.strip()
        ]

        if not cleaned_hashtags:
            return []

        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT consequent_hashtag
                    FROM hashtag_recommendations
                    WHERE platform = %s
                      AND antecedent_hashtag = ANY(%s)
                      AND NOT consequent_hashtag = ANY(%s)
                    ORDER BY confidence_score DESC,
                             support_score DESC,
                             lift_score DESC
                    LIMIT %s;
                    """,
                    (
                        platform,
                        cleaned_hashtags,
                        cleaned_hashtags,
                        limit,
                    ),
                )

                rows = cursor.fetchall()

        recommendations: list[str] = []
        seen: set[str] = set()

        for (hashtag,) in rows:
            if hashtag not in seen:
                recommendations.append(hashtag)
                seen.add(hashtag)

        return recommendations


class DashboardService:
    def summary(self) -> dict[str, Any]:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT COUNT(*) FROM posts;")
                total_posts = int(cursor.fetchone()[0])

                cursor.execute(
                    """
                    SELECT
                        COALESCE(SUM(likes), 0),
                        COALESCE(SUM(COALESCE(shares, 0)), 0)
                    FROM engagement_metrics;
                    """
                )
                total_likes, total_shares = cursor.fetchone()

                cursor.execute("SELECT COUNT(*) FROM hashtag_recommendations;")
                total_recommendation_rules = int(cursor.fetchone()[0])

                cursor.execute(
                    """
                    SELECT platform, COUNT(*)
                    FROM posts
                    GROUP BY platform
                    ORDER BY COUNT(*) DESC;
                    """
                )
                platform_counts = _rows_to_metrics(cursor.fetchall())
                trending_platform = (
                    platform_counts[0]["label"] if platform_counts else None
                )

                cursor.execute(
                    """
                    SELECT sentiment_label, COUNT(*)
                    FROM sentiment_analysis
                    GROUP BY sentiment_label
                    ORDER BY COUNT(*) DESC;
                    """
                )
                sentiment_counts = _rows_to_metrics(cursor.fetchall())
                average_sentiment = (
                    sentiment_counts[0]["label"] if sentiment_counts else "not analyzed"
                )

                cursor.execute(
                    """
                    SELECT
                        TO_CHAR(DATE(p.created_at), 'Dy') AS day_label,
                        SUM(CASE WHEN s.sentiment_label = 'positive' THEN 1 ELSE 0 END),
                        SUM(CASE WHEN s.sentiment_label = 'neutral' THEN 1 ELSE 0 END),
                        SUM(CASE WHEN s.sentiment_label = 'negative' THEN 1 ELSE 0 END)
                    FROM sentiment_analysis s
                    JOIN posts p
                      ON p.post_id = s.post_id
                    GROUP BY DATE(p.created_at), TO_CHAR(DATE(p.created_at), 'Dy')
                    ORDER BY DATE(p.created_at) ASC
                    LIMIT 7;
                    """
                )
                sentiment_trend = [
                    {
                        "date": date_label.strip(),
                        "positive": int(positive or 0),
                        "neutral": int(neutral or 0),
                        "negative": int(negative or 0),
                    }
                    for date_label, positive, neutral, negative in cursor.fetchall()
                ]

                cursor.execute(
                    """
                    SELECT hashtag, COUNT(*)
                    FROM posts
                    CROSS JOIN LATERAL unnest(hashtags) AS hashtag
                    WHERE hashtag IS NOT NULL
                      AND hashtag <> ''
                    GROUP BY hashtag
                    ORDER BY COUNT(*) DESC, hashtag ASC
                    LIMIT 10;
                    """
                )
                top_hashtags = _rows_to_metrics(cursor.fetchall())
                top_hashtag = (
                    f"#{top_hashtags[0]['label']}" if top_hashtags else None
                )

                cursor.execute(
                    """
                    SELECT platform, COUNT(*)
                    FROM hashtag_recommendations
                    GROUP BY platform
                    ORDER BY COUNT(*) DESC;
                    """
                )
                recommendation_rule_counts = _rows_to_metrics(cursor.fetchall())

                cursor.execute(
                    """
                    SELECT
                        p.platform,
                        ROUND(AVG(e.likes)::numeric, 2),
                        ROUND(AVG(COALESCE(e.shares, 0))::numeric, 2)
                    FROM posts p
                    JOIN engagement_metrics e
                      ON e.post_id = p.post_id
                    GROUP BY p.platform
                    ORDER BY p.platform ASC;
                    """
                )
                avg_engagement_by_platform = [
                    {
                        "platform": platform,
                        "avg_likes": float(avg_likes or 0),
                        "avg_shares": float(avg_shares or 0),
                    }
                    for platform, avg_likes, avg_shares in cursor.fetchall()
                ]

                cursor.execute(
                    """
                    SELECT EXTRACT(HOUR FROM created_at)::int AS hour, COUNT(*)
                    FROM posts
                    GROUP BY hour
                    ORDER BY hour ASC;
                    """
                )
                posting_hours = [
                    {
                        "label": f"{int(hour):02d}:00",
                        "value": int(count or 0),
                    }
                    for hour, count in cursor.fetchall()
                ]

                cursor.execute(
                    """
                    SELECT
                        p.post_id,
                        p.platform,
                        p.raw_text,
                        e.likes,
                        COALESCE(e.shares, 0),
                        s.sentiment_label
                    FROM posts p
                    JOIN engagement_metrics e
                      ON e.post_id = p.post_id
                    LEFT JOIN sentiment_analysis s
                      ON s.post_id = p.post_id
                    ORDER BY (e.likes + COALESCE(e.shares, 0)) DESC
                    LIMIT 10;
                    """
                )
                top_viral_posts = [
                    {
                        "post_id": post_id,
                        "platform": platform,
                        "raw_text": raw_text,
                        "likes": int(likes or 0),
                        "shares": int(shares or 0),
                        "sentiment": sentiment,
                    }
                    for post_id, platform, raw_text, likes, shares, sentiment
                    in cursor.fetchall()
                ]

        return {
            "total_posts": total_posts,
            "total_likes": int(total_likes or 0),
            "total_shares": int(total_shares or 0),
            "total_recommendation_rules": total_recommendation_rules,
            "average_sentiment": average_sentiment,
            "predicted_reach": int((total_likes or 0) + (total_shares or 0)),
            "trending_platform": trending_platform,
            "top_hashtag": top_hashtag,
            "platform_counts": platform_counts,
            "sentiment_counts": sentiment_counts,
            "sentiment_trend": sentiment_trend,
            "top_hashtags": top_hashtags,
            "recommendation_rule_counts": recommendation_rule_counts,
            "avg_engagement_by_platform": avg_engagement_by_platform,
            "country_distribution": [],
            "language_distribution": [],
            "posting_hours": posting_hours,
            "top_viral_posts": top_viral_posts,
        }


def _clean_prediction(value: Any) -> int:
    number = float(value)

    if not math.isfinite(number):
        return 0

    return max(int(round(number)), 0)


def _rows_to_metrics(rows: list[tuple[Any, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "label": str(label),
            "value": int(value or 0),
        }
        for label, value in rows
    ]
