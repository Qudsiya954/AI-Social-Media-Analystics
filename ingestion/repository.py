from psycopg2.extensions import connection

from database.connection import get_connection
from ingestion.schemas import NormalizedPost


UPSERT_POST_SQL = """
INSERT INTO posts (
    source_post_id,
    platform,
    entity,
    author_handle,
    author_followers,
    raw_text,
    cleaned_text,
    hashtags,
    mentions,
    char_count,
    uppercase_ratio,
    emoji_count,
    created_at
)
VALUES (
    %s, %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s, %s
)
ON CONFLICT (platform, source_post_id)
DO UPDATE SET
    entity = EXCLUDED.entity,
    author_handle = EXCLUDED.author_handle,
    author_followers = EXCLUDED.author_followers,
    raw_text = EXCLUDED.raw_text,
    cleaned_text = EXCLUDED.cleaned_text,
    hashtags = EXCLUDED.hashtags,
    mentions = EXCLUDED.mentions,
    char_count = EXCLUDED.char_count,
    uppercase_ratio = EXCLUDED.uppercase_ratio,
    emoji_count = EXCLUDED.emoji_count,
    created_at = EXCLUDED.created_at,
    ingested_at = NOW()
RETURNING post_id;
"""


UPSERT_ENGAGEMENT_SQL = """
INSERT INTO engagement_metrics (
    post_id,
    likes,
    shares,
    comments,
    views
)
VALUES (%s, %s, %s, %s, %s)
ON CONFLICT (post_id)
DO UPDATE SET
    likes = EXCLUDED.likes,
    shares = EXCLUDED.shares,
    comments = EXCLUDED.comments,
    views = EXCLUDED.views,
    collected_at = NOW();
"""
class PostRepository:
    def __init__(self) -> None:
        self._connection: connection | None = None

    def __enter__(self) -> "PostRepository":
        self._connection = get_connection()
        return self

    def __exit__(
        self,
        exception_type,
        exception_value,
        traceback,
    ) -> None:
        if self._connection is None:
            return

        if exception_type is not None:
            self._connection.rollback()

        self._connection.close()
        self._connection = None

    def save(self, post: NormalizedPost) -> int:
        if self._connection is None:
            raise RuntimeError(
                "PostRepository must be used inside a with block"
            )

        try:
            with self._connection.cursor() as cursor:
                cursor.execute(
                    UPSERT_POST_SQL,
                    (
                        post.source_post_id,
                        post.platform.value,
                        post.entity,
                        post.author_handle,
                        post.author_followers,
                        post.raw_text,
                        post.cleaned_text,
                        post.hashtags,
                        post.mentions,
                        post.char_count,
                        post.uppercase_ratio,
                        post.emoji_count,
                        post.created_at,
                    ),
                )

                result = cursor.fetchone()

                if result is None:
                    raise RuntimeError(
                        "Database did not return a post ID"
                    )

                post_id = result[0]

                cursor.execute(
                    UPSERT_ENGAGEMENT_SQL,
                    (
                        post_id,
                        post.likes,
                        post.shares,
                        post.comments,
                        post.views,
                    ),
                )

            self._connection.commit()
            return post_id

        except Exception:
            self._connection.rollback()
            raise