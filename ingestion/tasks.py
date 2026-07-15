
from __future__ import annotations

from ingestion.celery_app import celery_app
from ingestion.repository import PostRepository
from ingestion.schemas import NormalizedPost


@celery_app.task(
    name="ingestion.save_post",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def save_post_task(post_payload: dict) -> dict:
    post = NormalizedPost.model_validate(post_payload)

    with PostRepository() as repository:
        post_id = repository.save(post)

    return {
        "post_id": post_id,
        "platform": post.platform.value,
        "source_post_id": post.source_post_id,
    }
from ml_models.backfill_sentiment import backfill_sentiment


@celery_app.task(name="ingestion.backfill_sentiment_batch")
def backfill_sentiment_batch_task(batch_size: int = 100) -> dict:
    processed = backfill_sentiment(
        batch_size=batch_size,
        max_posts=batch_size,
    )

    return {
        "processed": processed,
    }