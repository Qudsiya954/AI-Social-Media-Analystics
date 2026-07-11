import ast
import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from ingestion.schemas import NormalizedPost, Platform
from pipeline.text_processor import extract_hashtags


def parse_linkedin_hashtags(value: str | None) -> list[str]:
    if not value:
        return []

    try:
        parsed_value = ast.literal_eval(value)
    except (ValueError, SyntaxError):
        return []

    if not isinstance(parsed_value, list):
        return []

    hashtags: list[str] = []

    for item in parsed_value:
        if isinstance(item, (list, tuple)) and item:
            hashtag = item[0]
        elif isinstance(item, str):
            hashtag = item
        else:
            continue

        normalized = str(hashtag).strip().lstrip("#").lower()

        if normalized and normalized not in hashtags:
            hashtags.append(normalized)

    return hashtags


def iter_linkedin_posts(csv_path: str | Path) -> Iterator[NormalizedPost]:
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

            # The first LinkedIn CSV column has a blank header.
            csv_post_id = (row.get("") or str(row_number)).strip()

            stored_hashtags = parse_linkedin_hashtags(
                row.get("hashtags")
            )
            text_hashtags = extract_hashtags(raw_text)

            hashtags = list(
                dict.fromkeys(stored_hashtags + text_hashtags)
            )

            yield NormalizedPost(
                source_post_id=csv_post_id,
                platform=Platform.LINKEDIN,
                entity=None,
                author_handle=row.get("author_handle"),
                author_followers=row.get("author_followers"),
                raw_text=raw_text,
                hashtags=hashtags,
                created_at=datetime.now(timezone.utc),
                likes=row.get("likes"),
                shares=None,
                comments=row.get("comments"),
                views=row.get("views"),
            )