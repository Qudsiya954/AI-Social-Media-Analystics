from __future__ import annotations

import argparse
import ast
import json
import re
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import pandas as pd
from mlxtend.frequent_patterns import apriori, association_rules
from mlxtend.preprocessing import TransactionEncoder
from psycopg2.extras import execute_values

from database.connection import get_connection
from pipeline.text_processor import extract_hashtags


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_TWITTER_PATH = ROOT_DIR / "data" / "historical" / "twitter.csv"
DEFAULT_LINKEDIN_PATH = ROOT_DIR / "data" / "historical" / "linkden.csv"
DEFAULT_ARTIFACT_DIR = ROOT_DIR / "ml_models" / "artifacts"

SUPPORTED_PLATFORMS = {
    "twitter": "twitter",
    "x": "twitter",
    "twitter/x": "twitter",
    "linkedin": "linkedin",
    "linkedIn": "linkedin",
}

RULE_COLUMNS = [
    "platform",
    "antecedent_hashtag",
    "consequent_hashtag",
    "support_score",
    "confidence_score",
    "lift_score",
]

HASHTAG_NORMALIZER = re.compile(r"[^a-z0-9_]+")
HASHTAG_STOPWORDS = {
    "ad",
    "ads",
    "sponsored",
    "promo",
    "promotion",
    "giveaway",
    "contest",
    "win",
    "free",
    "follow",
    "like",
    "share",
    "rt",
    "retweet",
    "repost",
    "1xbet",
    "bet",
    "betting",
}


def normalize_platform(platform_name: str) -> str:
    normalized = platform_name.strip().lower()

    if normalized not in SUPPORTED_PLATFORMS:
        raise ValueError(
            f"Unsupported platform '{platform_name}'. "
            "Use one of: twitter, x, twitter/x, linkedin."
        )

    return SUPPORTED_PLATFORMS[normalized]


def clean_hashtag(value: Any) -> str | None:
    if value is None:
        return None

    hashtag = str(value).strip().lower()
    hashtag = hashtag.lstrip("#")
    hashtag = HASHTAG_NORMALIZER.sub("", hashtag)

    if len(hashtag) < 2:
        return None

    if not any(character.isalpha() for character in hashtag):
        return None

    if hashtag in HASHTAG_STOPWORDS:
        return None

    return hashtag


def clean_hashtag_list(values: Iterable[Any]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()

    for value in values:
        hashtag = clean_hashtag(value)

        if hashtag and hashtag not in seen:
            cleaned.append(hashtag)
            seen.add(hashtag)

    return cleaned


def parse_linkedin_hashtags(value: Any) -> list[str]:
    if value is None:
        return []

    if isinstance(value, float) and pd.isna(value):
        return []

    if isinstance(value, (list, tuple, set)):
        parsed_value = value
    else:
        text = str(value).strip()

        if not text or text.lower() in {"nan", "none", "null", "[]"}:
            return []

        try:
            parsed_value = ast.literal_eval(text)
        except (ValueError, SyntaxError):
            return extract_hashtags(text)

    hashtags: list[Any] = []

    for item in parsed_value:
        if isinstance(item, (list, tuple)) and item:
            hashtags.append(item[0])
        else:
            hashtags.append(item)

    return clean_hashtag_list(hashtags)


def extract_twitter_transaction(row: pd.Series, text_column: str) -> list[str]:
    return clean_hashtag_list(extract_hashtags(row.get(text_column, "")))


def extract_linkedin_transaction(
    row: pd.Series,
    hashtags_column: str,
) -> list[str]:
    return parse_linkedin_hashtags(row.get(hashtags_column))


def extract_transactions(
    dataset: pd.DataFrame,
    platform_name: str,
    text_column: str | None = None,
    hashtags_column: str | None = None,
    min_hashtags_per_post: int = 2,
) -> list[list[str]]:
    platform = normalize_platform(platform_name)

    if platform == "twitter":
        selected_text_column = text_column or _first_existing_column(
            dataset,
            ["raw_text", "text", "tweet", "content"],
        )

        transactions = [
            extract_twitter_transaction(row, selected_text_column)
            for _, row in dataset.iterrows()
        ]

    elif platform == "linkedin":
        selected_hashtags_column = hashtags_column or _first_existing_column(
            dataset,
            ["hashtags", "hashtag"],
        )

        transactions = [
            extract_linkedin_transaction(row, selected_hashtags_column)
            for _, row in dataset.iterrows()
        ]

    else:
        raise ValueError(f"Unsupported platform '{platform_name}'")

    return [
        transaction
        for transaction in transactions
        if len(transaction) >= min_hashtags_per_post
    ]


def generate_rules(
    dataset: pd.DataFrame,
    platform_name: str,
    min_support: float = 0.003,
    min_confidence: float = 0.2,
    min_lift: float = 1.5,
    max_len: int = 2,
    min_hashtags_per_post: int = 2,
    min_rule_occurrences: int = 3,
    top_rules_per_antecedent: int = 5,
    text_column: str | None = None,
    hashtags_column: str | None = None,
) -> pd.DataFrame:
    platform = normalize_platform(platform_name)
    transactions = extract_transactions(
        dataset=dataset,
        platform_name=platform,
        text_column=text_column,
        hashtags_column=hashtags_column,
        min_hashtags_per_post=min_hashtags_per_post,
    )

    if not transactions:
        return empty_rules_frame()

    transaction_encoder = TransactionEncoder()
    encoded_transactions = transaction_encoder.fit(transactions).transform(
        transactions
    )
    transaction_frame = pd.DataFrame(
        encoded_transactions,
        columns=transaction_encoder.columns_,
    )

    frequent_itemsets = apriori(
        transaction_frame,
        min_support=min_support,
        use_colnames=True,
        max_len=max_len,
    )

    if frequent_itemsets.empty:
        return empty_rules_frame()

    raw_rules = association_rules(
        frequent_itemsets,
        metric="confidence",
        min_threshold=min_confidence,
    )

    if raw_rules.empty:
        return empty_rules_frame()

    raw_rules["occurrence_count"] = (
        raw_rules["support"] * len(transactions)
    ).round().astype(int)

    raw_rules = raw_rules[
        (raw_rules["lift"] >= min_lift)
        & (raw_rules["confidence"] >= min_confidence)
        & (raw_rules["occurrence_count"] >= min_rule_occurrences)
        & (raw_rules["antecedents"].map(len) == 1)
        & (raw_rules["consequents"].map(len) == 1)
    ].copy()

    if raw_rules.empty:
        return empty_rules_frame()

    rules = pd.DataFrame(
        {
            "platform": platform,
            "antecedent_hashtag": raw_rules["antecedents"].map(
                lambda itemset: next(iter(itemset))
            ),
            "consequent_hashtag": raw_rules["consequents"].map(
                lambda itemset: next(iter(itemset))
            ),
            "support_score": raw_rules["support"].round(6),
            "confidence_score": raw_rules["confidence"].round(6),
            "lift_score": raw_rules["lift"].round(3),
        }
    )

    rules = rules.sort_values(
        by=["confidence_score", "support_score", "lift_score"],
        ascending=[False, False, False],
    ).reset_index(drop=True)

    rules = (
        rules.groupby(["platform", "antecedent_hashtag"], group_keys=False)
        .head(top_rules_per_antecedent)
        .reset_index(drop=True)
    )

    return rules[RULE_COLUMNS]


def generate_all_rules(
    twitter_df: pd.DataFrame,
    linkedin_df: pd.DataFrame,
    min_support: float = 0.003,
    min_confidence: float = 0.2,
    min_lift: float = 1.5,
    min_rule_occurrences: int = 3,
    top_rules_per_antecedent: int = 5,
    limit_per_platform: int | None = None,
) -> pd.DataFrame:
    platform_rules = [
        generate_rules(
            dataset=twitter_df,
            platform_name="twitter",
            min_support=min_support,
            min_confidence=min_confidence,
            min_lift=min_lift,
            min_rule_occurrences=min_rule_occurrences,
            top_rules_per_antecedent=top_rules_per_antecedent,
        ),
        generate_rules(
            dataset=linkedin_df,
            platform_name="linkedin",
            min_support=min_support,
            min_confidence=min_confidence,
            min_lift=min_lift,
            min_rule_occurrences=min_rule_occurrences,
            top_rules_per_antecedent=top_rules_per_antecedent,
        ),
    ]

    non_empty_rules = [rules for rules in platform_rules if not rules.empty]

    if not non_empty_rules:
        return empty_rules_frame()

    all_rules = pd.concat(non_empty_rules, ignore_index=True)

    if limit_per_platform is not None:
        all_rules = (
            all_rules.groupby("platform", group_keys=False)
            .head(limit_per_platform)
            .reset_index(drop=True)
        )

    return all_rules[RULE_COLUMNS]


def recommend_hashtags(
    rules: pd.DataFrame,
    platform: str,
    current_hashtags: Sequence[str],
    limit: int = 10,
) -> list[str]:
    normalized_platform = normalize_platform(platform)
    current = set(clean_hashtag_list(current_hashtags))

    if not current or rules.empty:
        return []

    filtered_rules = rules[
        (rules["platform"] == normalized_platform)
        & (rules["antecedent_hashtag"].isin(current))
        & (~rules["consequent_hashtag"].isin(current))
    ].copy()

    if filtered_rules.empty:
        return []

    filtered_rules = filtered_rules.sort_values(
        by=["confidence_score", "support_score", "lift_score"],
        ascending=[False, False, False],
    )

    recommendations: list[str] = []
    seen: set[str] = set()

    for hashtag in filtered_rules["consequent_hashtag"]:
        if hashtag not in seen:
            recommendations.append(hashtag)
            seen.add(hashtag)

        if len(recommendations) >= limit:
            break

    return recommendations


def save_rule_artifacts(
    rules: pd.DataFrame,
    artifact_dir: Path = DEFAULT_ARTIFACT_DIR,
) -> tuple[Path, Path]:
    artifact_dir.mkdir(parents=True, exist_ok=True)

    csv_path = artifact_dir / "hashtag_rules.csv"
    json_path = artifact_dir / "hashtag_rules.json"

    rules.to_csv(csv_path, index=False)
    json_path.write_text(
        json.dumps(
            rules.to_dict(orient="records"),
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    return csv_path, json_path


def load_rule_artifacts(
    artifact_dir: Path = DEFAULT_ARTIFACT_DIR,
) -> pd.DataFrame:
    csv_path = artifact_dir / "hashtag_rules.csv"

    if not csv_path.exists():
        raise FileNotFoundError(f"Rule artifact not found: {csv_path}")

    return pd.read_csv(csv_path)


def replace_recommendations_in_database(
    rules: pd.DataFrame,
    platforms: Sequence[str] | None = None,
) -> int:
    if platforms is None:
        platforms_to_replace = sorted(rules["platform"].unique().tolist())
    else:
        platforms_to_replace = [
            normalize_platform(platform) for platform in platforms
        ]

    with get_connection() as connection:
        with connection.cursor() as cursor:
            if platforms_to_replace:
                cursor.execute(
                    """
                    DELETE FROM hashtag_recommendations
                    WHERE platform = ANY(%s);
                    """,
                    (platforms_to_replace,),
                )

            if rules.empty:
                return 0

            records = [
                (
                    row.platform,
                    row.antecedent_hashtag,
                    row.consequent_hashtag,
                    _numeric_score(row.support_score, decimals=6),
                    _numeric_score(row.confidence_score, decimals=6),
                    _numeric_score(row.lift_score, decimals=3, max_value=99999.999),
                )
                for row in rules.itertuples(index=False)
            ]

            execute_values(
                cursor,
                """
                INSERT INTO hashtag_recommendations (
                    platform,
                    antecedent_hashtag,
                    consequent_hashtag,
                    support_score,
                    confidence_score,
                    lift_score
                )
                VALUES %s;
                """,
                records,
            )

    return len(rules)


def load_default_datasets(
    twitter_path: Path = DEFAULT_TWITTER_PATH,
    linkedin_path: Path = DEFAULT_LINKEDIN_PATH,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    twitter_df = pd.read_csv(twitter_path)
    linkedin_df = pd.read_csv(linkedin_path)

    return twitter_df, linkedin_df


def empty_rules_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=RULE_COLUMNS)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Train platform-specific hashtag recommendation rules "
            "with Apriori association mining."
        )
    )

    parser.add_argument("--twitter", type=Path, default=DEFAULT_TWITTER_PATH)
    parser.add_argument("--linkedin", type=Path, default=DEFAULT_LINKEDIN_PATH)
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=DEFAULT_ARTIFACT_DIR,
    )
    parser.add_argument("--min-support", type=float, default=0.003)
    parser.add_argument("--min-confidence", type=float, default=0.2)
    parser.add_argument("--min-lift", type=float, default=1.5)
    parser.add_argument("--min-rule-occurrences", type=int, default=3)
    parser.add_argument("--top-rules-per-antecedent", type=int, default=5)
    parser.add_argument("--limit-per-platform", type=int, default=None)
    parser.add_argument(
        "--insert-db",
        action="store_true",
        help="Replace existing platform rules in PostgreSQL.",
    )
    parser.add_argument(
        "--no-save",
        action="store_true",
        help="Generate rules without writing CSV/JSON artifacts.",
    )

    return parser.parse_args()


def main() -> None:
    arguments = parse_arguments()

    if arguments.min_support <= 0 or arguments.min_support > 1:
        raise ValueError("--min-support must be in the range (0, 1]")

    if arguments.min_confidence <= 0 or arguments.min_confidence > 1:
        raise ValueError("--min-confidence must be in the range (0, 1]")

    if arguments.min_rule_occurrences < 1:
        raise ValueError("--min-rule-occurrences must be at least 1")

    if arguments.top_rules_per_antecedent < 1:
        raise ValueError("--top-rules-per-antecedent must be at least 1")

    twitter_df, linkedin_df = load_default_datasets(
        twitter_path=arguments.twitter,
        linkedin_path=arguments.linkedin,
    )

    rules = generate_all_rules(
        twitter_df=twitter_df,
        linkedin_df=linkedin_df,
        min_support=arguments.min_support,
        min_confidence=arguments.min_confidence,
        min_lift=arguments.min_lift,
        min_rule_occurrences=arguments.min_rule_occurrences,
        top_rules_per_antecedent=arguments.top_rules_per_antecedent,
        limit_per_platform=arguments.limit_per_platform,
    )

    print(f"Generated {len(rules)} hashtag recommendation rules.")

    if not rules.empty:
        print(rules["platform"].value_counts().to_string())
        print(rules.head(10).to_string(index=False))

    if not arguments.no_save:
        csv_path, json_path = save_rule_artifacts(
            rules=rules,
            artifact_dir=arguments.artifact_dir,
        )
        print(f"Saved CSV artifact: {csv_path}")
        print(f"Saved JSON artifact: {json_path}")

    if arguments.insert_db:
        inserted_count = replace_recommendations_in_database(
            rules=rules,
            platforms=["twitter", "linkedin"],
        )
        print(
            "Replaced hashtag recommendations in PostgreSQL: "
            f"{inserted_count} rows inserted."
        )


def _first_existing_column(
    dataset: pd.DataFrame,
    candidates: Sequence[str],
) -> str:
    for candidate in candidates:
        if candidate in dataset.columns:
            return candidate

    raise ValueError(
        "None of the expected columns were found. Expected one of: "
        + ", ".join(candidates)
    )


def _numeric_score(
    value: Any,
    decimals: int,
    max_value: float | None = None,
) -> float:
    score = round(float(value), decimals)

    if max_value is not None:
        score = min(score, max_value)

    return score


if __name__ == "__main__":
    main()
