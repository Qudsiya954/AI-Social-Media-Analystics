from __future__ import annotations

import argparse
import time
import uuid
from collections import deque
from collections.abc import Iterable, Iterator
from pathlib import Path

from ingestion.linkedin_adapter import iter_linkedin_posts
from ingestion.reddit_adapter import (
    DEFAULT_DATASET_NAME,
    DEFAULT_SPLIT,
    iter_reddit_posts,
)
from ingestion.repository import PostRepository
from ingestion.schemas import NormalizedPost
from ingestion.tasks import save_post_task
from ingestion.twitter_adapter import iter_twitter_posts


ROOT_DIR = Path(__file__).resolve().parents[1]

DEFAULT_TWITTER_PATH = ROOT_DIR / "data" / "historical" / "twitter.csv"
DEFAULT_LINKEDIN_PATH = ROOT_DIR / "data" / "historical" / "linkden.csv"

VALID_SOURCES = {"twitter", "linkedin", "reddit"}


def round_robin(
    streams: Iterable[Iterator[NormalizedPost]],
) -> Iterator[NormalizedPost]:
    active_streams = deque(iter(stream) for stream in streams)

    while active_streams:
        current_stream = active_streams.popleft()

        try:
            post = next(current_stream)
        except StopIteration:
            continue

        yield post
        active_streams.append(current_stream)


def parse_sources(value: str) -> list[str]:
    sources = [
        source.strip().lower()
        for source in value.split(",")
        if source.strip()
    ]

    unknown_sources = sorted(set(sources) - VALID_SOURCES)

    if unknown_sources:
        raise ValueError(
            "Unknown source(s): "
            + ", ".join(unknown_sources)
            + ". Valid sources: "
            + ", ".join(sorted(VALID_SOURCES))
        )

    if not sources:
        raise ValueError("At least one source is required")

    return sources


def build_streams(
    *,
    sources: list[str],
    twitter_path: Path,
    linkedin_path: Path,
    reddit_dataset: str,
    reddit_split: str,
    reddit_start: int,
) -> list[Iterator[NormalizedPost]]:
    streams: list[Iterator[NormalizedPost]] = []

    if "twitter" in sources:
        streams.append(iter_twitter_posts(twitter_path))

    if "linkedin" in sources:
        streams.append(iter_linkedin_posts(linkedin_path))

    if "reddit" in sources:
        streams.append(
            iter_reddit_posts(
                dataset_name=reddit_dataset,
                split=reddit_split,
                start=reddit_start,
            )
        )

    return streams


def make_demo_unique(
    post: NormalizedPost,
    run_id: str,
    sequence_number: int,
) -> NormalizedPost:
    return post.model_copy(
        update={
            "source_post_id": (
                f"{post.source_post_id}:demo:{run_id}:{sequence_number}"
            )
        }
    )


def post_to_payload(post: NormalizedPost) -> dict:
    return post.model_dump(mode="json")


def save_batch_direct(batch: list[NormalizedPost]) -> int:
    saved_count = 0

    with PostRepository() as repository:
        for post in batch:
            repository.save(post)
            saved_count += 1

    return saved_count


def enqueue_batch_celery(batch: list[NormalizedPost]) -> int:
    queued_count = 0

    for post in batch:
        save_post_task.delay(post_to_payload(post))
        queued_count += 1

    return queued_count


def flush_batch(
    *,
    batch: list[NormalizedPost],
    mode: str,
    celery_threshold: int,
) -> tuple[str, int]:
    if not batch:
        return "none", 0

    selected_mode = mode

    if mode == "auto":
        selected_mode = (
            "celery"
            if len(batch) >= celery_threshold
            else "direct"
        )

    if selected_mode == "celery":
        try:
            queued_count = enqueue_batch_celery(batch)
            return "celery", queued_count
        except Exception as exc:
            print(
                "[buffer] Celery/Redis unavailable. "
                f"Falling back to direct DB insert. Reason: {exc}"
            )

    saved_count = save_batch_direct(batch)
    return "direct", saved_count


def should_store_post(
    post: NormalizedPost,
    sample_every: int,
    sequence_number: int,
    min_hashtags: int,
    require_text: bool,
) -> bool:
    if require_text and not post.raw_text.strip():
        return False

    if min_hashtags > 0 and len(post.hashtags) < min_hashtags:
        return False

    if sample_every > 1 and sequence_number % sample_every != 0:
        return False

    return True


def run_buffered_replay(
    *,
    sources: list[str],
    twitter_path: Path,
    linkedin_path: Path,
    reddit_dataset: str,
    reddit_split: str,
    reddit_start: int,
    mode: str,
    batch_size: int,
    celery_threshold: int,
    pause_seconds: float,
    limit: int | None,
    loop: bool,
    demo_unique_ids: bool,
    sample_every: int,
    min_hashtags: int,
    require_text: bool,
) -> None:
    run_id = uuid.uuid4().hex[:8]
    total_seen = 0
    batch_number = 0

    while True:
        emitted_this_cycle = 0
        batch: list[NormalizedPost] = []

        stream = round_robin(
            build_streams(
                sources=sources,
                twitter_path=twitter_path,
                linkedin_path=linkedin_path,
                reddit_dataset=reddit_dataset,
                reddit_split=reddit_split,
                reddit_start=reddit_start,
            )
        )

        for post in stream:
            if limit is not None and total_seen >= limit:
                if batch:
                    batch_number += 1
                    used_mode, count = flush_batch(
                        batch=batch,
                        mode=mode,
                        celery_threshold=celery_threshold,
                    )
                    print(
                        f"[batch {batch_number}] {used_mode}: "
                        f"{count} posts"
                    )
                return

            total_seen += 1
            emitted_this_cycle += 1

            if not should_store_post(
                post=post,
                sample_every=sample_every,
                sequence_number=total_seen,
                min_hashtags=min_hashtags,
                require_text=require_text,
            ):
                continue

            if demo_unique_ids:
                post = make_demo_unique(post, run_id, total_seen)

            batch.append(post)

            if len(batch) >= batch_size:
                batch_number += 1
                used_mode, count = flush_batch(
                    batch=batch,
                    mode=mode,
                    celery_threshold=celery_threshold,
                )

                print(
                    f"[batch {batch_number}] {used_mode}: "
                    f"{count} posts | total={total_seen}"
                )

                batch = []

                if pause_seconds > 0:
                    time.sleep(pause_seconds)

        if batch:
            batch_number += 1
            used_mode, count = flush_batch(
                batch=batch,
                mode=mode,
                celery_threshold=celery_threshold,
            )

            print(
                f"[batch {batch_number}] {used_mode}: "
                f"{count} posts | total={total_seen}"
            )

        if not loop or emitted_this_cycle == 0:
            return


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Replay posts in batches with optional Redis/Celery buffering."
        )
    )

    parser.add_argument(
        "--sources",
        default="twitter,linkedin",
        help="Comma-separated sources: twitter,linkedin,reddit",
    )
    parser.add_argument("--twitter", type=Path, default=DEFAULT_TWITTER_PATH)
    parser.add_argument("--linkedin", type=Path, default=DEFAULT_LINKEDIN_PATH)
    parser.add_argument("--reddit-dataset", default=DEFAULT_DATASET_NAME)
    parser.add_argument("--reddit-split", default=DEFAULT_SPLIT)
    parser.add_argument("--reddit-start", type=int, default=0)

    parser.add_argument(
        "--mode",
        choices=["direct", "celery", "auto"],
        default="auto",
        help=(
            "direct = insert immediately, "
            "celery = always queue, "
            "auto = queue only when batch is large"
        ),
    )
    parser.add_argument("--batch-size", type=int, default=25)
    parser.add_argument("--celery-threshold", type=int, default=100)
    parser.add_argument("--pause", type=float, default=5.0)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--loop", action="store_true")
    parser.add_argument(
        "--sample-every",
        type=int,
        default=1,
        help="Store only every Nth post. Use 1 to store all selected posts.",
    )
    parser.add_argument(
        "--min-hashtags",
        type=int,
        default=0,
        help="Store only posts with at least this many hashtags.",
    )
    parser.add_argument(
        "--allow-empty-text",
        action="store_true",
    )

    parser.add_argument(
        "--demo-unique-ids",
        action="store_true",
        help=(
            "Append a run ID to source_post_id so repeated demo batches "
            "create new dashboard rows instead of upserting old rows."
        ),
    )

    return parser.parse_args()


def main() -> None:
    args = parse_arguments()

    if args.batch_size < 1:
        raise ValueError("--batch-size must be at least 1")

    if args.celery_threshold < 1:
        raise ValueError("--celery-threshold must be at least 1")

    if args.pause < 0:
        raise ValueError("--pause cannot be negative")

    if args.limit is not None and args.limit < 1:
        raise ValueError("--limit must be at least 1")

    if args.sample_every < 1:
        raise ValueError("--sample-every must be at least 1")

    if args.min_hashtags < 0:
        raise ValueError("--min-hashtags cannot be negative")

    sources = parse_sources(args.sources)

    run_buffered_replay(
        sources=sources,
        twitter_path=args.twitter,
        linkedin_path=args.linkedin,
        reddit_dataset=args.reddit_dataset,
        reddit_split=args.reddit_split,
        reddit_start=args.reddit_start,
        mode=args.mode,
        batch_size=args.batch_size,
        celery_threshold=args.celery_threshold,
        pause_seconds=args.pause,
        limit=args.limit,
        loop=args.loop,
        demo_unique_ids=args.demo_unique_ids,
        sample_every=args.sample_every,
        min_hashtags=args.min_hashtags,
        require_text=not args.allow_empty_text,
    )


if __name__ == "__main__":
    main()
