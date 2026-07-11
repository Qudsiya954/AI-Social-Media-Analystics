import argparse
import hashlib
from collections.abc import Iterator
from contextlib import nullcontext
from datetime import datetime, timezone

from datasets import load_dataset

from ingestion.repository import PostRepository
from ingestion.schemas import NormalizedPost, Platform


DEFAULT_DATASET_NAME = "sentence-transformers/reddit-title-body"
DEFAULT_SPLIT = "train"


def build_reddit_text(title: str | None, body: str | None) -> str:
    title = (title or "").strip()
    body = (body or "").strip()

    return "\n\n".join(part for part in (title, body) if part)


def build_reddit_source_id(index: int, raw_text: str) -> str:
    digest = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()[:16]
    return f"hf-reddit-title-body:{index}:{digest}"


def normalize_reddit_sample(
    sample: dict,
    index: int,
) -> NormalizedPost | None:
    raw_text = build_reddit_text(
        title=sample.get("title"),
        body=sample.get("body"),
    )

    if not raw_text:
        return None

    return NormalizedPost(
        source_post_id=build_reddit_source_id(index, raw_text),
        platform=Platform.REDDIT,
        entity="huggingface/reddit-title-body",
        author_handle=None,
        author_followers=None,
        raw_text=raw_text,
        created_at=datetime.now(timezone.utc),
        likes=0,
        shares=None,
        comments=0,
        views=None,
    )


def iter_reddit_posts(
    dataset_name: str = DEFAULT_DATASET_NAME,
    split: str = DEFAULT_SPLIT,
    start: int = 0,
) -> Iterator[NormalizedPost]:
    dataset = load_dataset(
        dataset_name,
        split=split,
        streaming=True,
    )

    for index, sample in enumerate(dataset):
        if index < start:
            continue

        post = normalize_reddit_sample(
            sample=sample,
            index=index,
        )

        if post is not None:
            yield post


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Load Reddit posts from a Hugging Face dataset."
    )

    parser.add_argument(
        "--dataset",
        default=DEFAULT_DATASET_NAME,
    )
    parser.add_argument(
        "--split",
        default=DEFAULT_SPLIT,
    )
    parser.add_argument(
        "--start",
        type=int,
        default=0,
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
    )

    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()

    if arguments.start < 0:
        raise ValueError("--start cannot be negative")

    if arguments.limit is not None and arguments.limit < 1:
        raise ValueError("--limit must be at least 1")

    repository_context = (
        nullcontext(None)
        if arguments.dry_run
        else PostRepository()
    )

    saved = 0

    with repository_context as repository:
        for post in iter_reddit_posts(
            dataset_name=arguments.dataset,
            split=arguments.split,
            start=arguments.start,
        ):
            if repository is None:
                result = "preview"
            else:
                post_id = repository.save(post)
                result = f"post_id={post_id}"

            saved += 1
            preview = post.raw_text.replace("\n", " ")[:100]

            print(f"[{saved}] reddit {result} | {preview}")

            if saved >= arguments.limit:
                break


if __name__ == "__main__":
    main()