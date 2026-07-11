import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from ingestion.schemas import NormalizedPost, Platform


def iter_twitter_posts(csv_path: str | Path) -> Iterator[NormalizedPost]:
    csv_path = Path(csv_path)

    with csv_path.open(
        mode="r",
        encoding="utf-8-sig",
        newline="",
    ) as csv_file:
        reader = csv.DictReader(csv_file)

        for row_number, row in enumerate(reader, start=1):
            raw_text = (row.get("raw_text") or "").strip()

            if not raw_text:
                continue

            tweet_id = (row.get("tweet_id") or str(row_number)).strip()

            # tweet_id is duplicated in the supplied dataset.
            # Adding row_number creates a stable unique source ID.
            source_post_id = f"{tweet_id}:{row_number}"

            yield NormalizedPost(
                source_post_id=source_post_id,
                platform=Platform.TWITTER,
                entity=row.get("entity"),
                author_handle=None,
                author_followers=None,
                raw_text=raw_text,
                created_at=datetime.now(timezone.utc),
                likes=0,
                shares=None,
                comments=0,
                views=None,
            )