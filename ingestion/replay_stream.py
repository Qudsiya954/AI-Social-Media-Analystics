import argparse
import time
from collections import deque
from collections.abc import Iterable, Iterator
from contextlib import nullcontext
from pathlib import Path

from ingestion.linkedin_adapter import iter_linkedin_posts
from ingestion.reddit_adapter import (
    DEFAULT_DATASET_NAME,
    DEFAULT_SPLIT,
    iter_reddit_posts,
)
from ingestion.repository import PostRepository
from ingestion.schemas import NormalizedPost
from ingestion.twitter_adapter import iter_twitter_posts


ROOT_DIR = Path(__file__).resolve().parents[1]

DEFAULT_TWITTER_PATH = (
    ROOT_DIR / "data" / "historical" / "twitter.csv"
)
DEFAULT_LINKEDIN_PATH = (
    ROOT_DIR / "data" / "historical" / "linkden.csv"
)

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
            + ". Valid sources are: "
            + ", ".join(sorted(VALID_SOURCES))
        )

    if not sources:
        raise ValueError("At least one source is required")

    return sources


def build_streams(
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


def replay(
    sources: list[str],
    twitter_path: Path,
    linkedin_path: Path,
    reddit_dataset: str,
    reddit_split: str,
    reddit_start: int,
    delay: float,
    limit: int | None,
    loop: bool,
    dry_run: bool,
) -> None:
    total_emitted = 0

    repository_context = (
        nullcontext(None) if dry_run else PostRepository()
    )

    with repository_context as repository:
        while True:
            emitted_this_cycle = 0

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
                if limit is not None and total_emitted >= limit:
                    return

                if repository is None:
                    result = "preview"
                else:
                    post_id = repository.save(post)
                    result = f"post_id={post_id}"

                total_emitted += 1
                emitted_this_cycle += 1

                preview = post.raw_text.replace("\n", " ")[:100]

                print(
                    f"[{total_emitted}] "
                    f"{post.platform.value:<8} "
                    f"{result} | {preview}"
                )

                if delay > 0:
                    time.sleep(delay)

            if not loop or emitted_this_cycle == 0:
                return


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Replay historical/social posts as a live-like stream."
    )

    parser.add_argument(
        "--sources",
        default="twitter,linkedin,reddit",
        help="Comma-separated sources: twitter,linkedin,reddit",
    )
    parser.add_argument(
        "--twitter",
        type=Path,
        default=DEFAULT_TWITTER_PATH,
    )
    parser.add_argument(
        "--linkedin",
        type=Path,
        default=DEFAULT_LINKEDIN_PATH,
    )
    parser.add_argument(
        "--reddit-dataset",
        default=DEFAULT_DATASET_NAME,
    )
    parser.add_argument(
        "--reddit-split",
        default=DEFAULT_SPLIT,
    )
    parser.add_argument(
        "--reddit-start",
        type=int,
        default=0,
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
        help="Seconds between posts.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum total number of posts to emit.",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="Restart finite sources after reaching their end.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print posts without saving them.",
    )

    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()

    if arguments.delay < 0:
        raise ValueError("--delay cannot be negative")

    if arguments.limit is not None and arguments.limit < 1:
        raise ValueError("--limit must be at least 1")

    if arguments.reddit_start < 0:
        raise ValueError("--reddit-start cannot be negative")

    sources = parse_sources(arguments.sources)

    try:
        replay(
            sources=sources,
            twitter_path=arguments.twitter,
            linkedin_path=arguments.linkedin,
            reddit_dataset=arguments.reddit_dataset,
            reddit_split=arguments.reddit_split,
            reddit_start=arguments.reddit_start,
            delay=arguments.delay,
            limit=arguments.limit,
            loop=arguments.loop,
            dry_run=arguments.dry_run,
        )
    except KeyboardInterrupt:
        print("\nReplay stopped.")


if __name__ == "__main__":
    main()