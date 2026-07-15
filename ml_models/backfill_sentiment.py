from __future__ import annotations

import argparse
from pathlib import Path

from transformers import pipeline

from database.connection import get_connection


ROOT_DIR = Path(__file__).resolve().parents[1]

SENTIMENT_MODEL_NAME = "cardiffnlp/twitter-roberta-base-sentiment-latest"
MODEL_VERSION = "twitter-roberta-base-sentiment-latest"


FETCH_POSTS_SQL = """
SELECT p.post_id, p.cleaned_text
FROM posts p
LEFT JOIN sentiment_analysis s
  ON s.post_id = p.post_id
WHERE s.post_id IS NULL
ORDER BY p.created_at ASC
LIMIT %s;
"""


UPSERT_SENTIMENT_SQL = """
INSERT INTO sentiment_analysis (
    post_id,
    sentiment_label,
    confidence_score,
    model_version
)
VALUES (%s, %s, %s, %s)
ON CONFLICT (post_id)
DO UPDATE SET
    sentiment_label = EXCLUDED.sentiment_label,
    confidence_score = EXCLUDED.confidence_score,
    model_version = EXCLUDED.model_version,
    analyzed_at = NOW();
"""


LABEL_MAP = {
    "label_0": "negative",
    "label_1": "neutral",
    "label_2": "positive",
    "negative": "negative",
    "neutral": "neutral",
    "positive": "positive",
}


def load_classifier():
    return pipeline(
        task="sentiment-analysis",
        model=SENTIMENT_MODEL_NAME,
        tokenizer=SENTIMENT_MODEL_NAME,
    )


def normalize_sentiment(result: dict) -> tuple[str, float]:
    raw_label = str(result["label"]).lower()
    label = LABEL_MAP.get(raw_label, raw_label)
    confidence_score = round(float(result["score"]), 4)

    return label, confidence_score


def fetch_unanalyzed_posts(limit: int) -> list[tuple[int, str]]:
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(FETCH_POSTS_SQL, (limit,))
            return cursor.fetchall()


def save_sentiments(rows: list[tuple[int, str, float]]) -> None:
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.executemany(
                UPSERT_SENTIMENT_SQL,
                [
                    (
                        post_id,
                        sentiment_label,
                        confidence_score,
                        MODEL_VERSION,
                    )
                    for post_id, sentiment_label, confidence_score in rows
                ],
            )


def backfill_sentiment(batch_size: int, max_posts: int | None) -> int:
    classifier = load_classifier()
    total_processed = 0

    while True:
        remaining_limit = batch_size

        if max_posts is not None:
            remaining = max_posts - total_processed

            if remaining <= 0:
                break

            remaining_limit = min(batch_size, remaining)

        posts = fetch_unanalyzed_posts(remaining_limit)

        if not posts:
            break

        saved_rows: list[tuple[int, str, float]] = []

        for post_id, cleaned_text in posts:
            text = (cleaned_text or "").strip()

            if not text:
                text = "neutral"

            result = classifier(text[:512])[0]
            sentiment_label, confidence_score = normalize_sentiment(result)

            saved_rows.append(
                (
                    post_id,
                    sentiment_label,
                    confidence_score,
                )
            )

        save_sentiments(saved_rows)

        total_processed += len(saved_rows)

        print(
            f"Processed {total_processed} sentiment rows..."
        )

    return total_processed


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Backfill sentiment_analysis for existing posts."
    )

    parser.add_argument(
        "--batch-size",
        type=int,
        default=25,
    )
    parser.add_argument(
        "--max-posts",
        type=int,
        default=None,
    )

    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()

    if arguments.batch_size < 1:
        raise ValueError("--batch-size must be at least 1")

    if arguments.max_posts is not None and arguments.max_posts < 1:
        raise ValueError("--max-posts must be at least 1")

    total_processed = backfill_sentiment(
        batch_size=arguments.batch_size,
        max_posts=arguments.max_posts,
    )

    print(
        f"Sentiment backfill complete. Rows processed: {total_processed}"
    )


if __name__ == "__main__":
    main()