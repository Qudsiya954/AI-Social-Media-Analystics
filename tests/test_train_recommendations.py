import pandas as pd

from ml_models.train_recommendations import (
    clean_hashtag_list,
    generate_rules,
    parse_linkedin_hashtags,
    recommend_hashtags,
)


def test_generate_twitter_rules_are_platform_specific() -> None:
    twitter_df = pd.DataFrame(
        {
            "raw_text": [
                "#AI #ChatGPT #LLM",
                "#AI and #ChatGPT are trending",
                "#AI #MachineLearning",
                "#Fitness #Health",
            ]
        }
    )

    rules = generate_rules(
        twitter_df,
        "twitter",
        min_support=0.2,
        min_confidence=0.2,
        min_lift=1.0,
        min_rule_occurrences=1,
    )

    assert not rules.empty
    assert set(rules["platform"]) == {"twitter"}
    assert set(rules.columns) == {
        "platform",
        "antecedent_hashtag",
        "consequent_hashtag",
        "support_score",
        "confidence_score",
        "lift_score",
    }


def test_parse_linkedin_hashtags_reads_list_pairs() -> None:
    value = (
        "[['#WorkBasedLearning', 'https://example.com'], "
        "['#USA', 'https://example.com'], "
        "['#USA', 'https://example.com']]"
    )

    assert parse_linkedin_hashtags(value) == ["workbasedlearning", "usa"]


def test_generate_linkedin_rules_from_hashtag_column() -> None:
    linkedin_df = pd.DataFrame(
        {
            "hashtags": [
                "[['#career', 'url'], ['#jobs', 'url']]",
                "[['#career', 'url'], ['#hiring', 'url']]",
                "[['#career', 'url'], ['#jobs', 'url']]",
                "[['#food', 'url'], ['#travel', 'url']]",
            ]
        }
    )

    rules = generate_rules(
        linkedin_df,
        "linkedin",
        min_support=0.2,
        min_confidence=0.2,
        min_lift=1.0,
        min_rule_occurrences=1,
    )

    assert not rules.empty
    assert set(rules["platform"]) == {"linkedin"}


def test_recommend_hashtags_filters_current_hashtags() -> None:
    rules = pd.DataFrame(
        [
            {
                "platform": "twitter",
                "antecedent_hashtag": "ai",
                "consequent_hashtag": "chatgpt",
                "support_score": 0.4,
                "confidence_score": 0.8,
                "lift_score": 2.0,
            },
            {
                "platform": "twitter",
                "antecedent_hashtag": "ai",
                "consequent_hashtag": "llm",
                "support_score": 0.3,
                "confidence_score": 0.7,
                "lift_score": 1.8,
            },
            {
                "platform": "linkedin",
                "antecedent_hashtag": "ai",
                "consequent_hashtag": "career",
                "support_score": 0.2,
                "confidence_score": 0.6,
                "lift_score": 1.5,
            },
        ]
    )

    assert recommend_hashtags(rules, "twitter", ["#AI"]) == [
        "chatgpt",
        "llm",
    ]


def test_clean_hashtag_list_removes_empty_duplicates_and_symbols() -> None:
    assert clean_hashtag_list(["#AI", "ai", "", None, "#Machine-Learning"]) == [
        "ai",
        "machinelearning",
    ]


def test_clean_hashtag_list_removes_low_value_stopwords() -> None:
    assert clean_hashtag_list(["#AI", "#1xbet", "#Free", "#ChatGPT"]) == [
        "ai",
        "chatgpt",
    ]


def test_generate_rules_limits_rules_per_antecedent() -> None:
    twitter_df = pd.DataFrame(
        {
            "raw_text": [
                "#ai #chatgpt",
                "#ai #chatgpt",
                "#ai #llm",
                "#ai #llm",
                "#ai #machinelearning",
                "#ai #machinelearning",
                "#ai #datascience",
                "#ai #datascience",
                "#ai #python",
                "#ai #python",
            ]
        }
    )

    rules = generate_rules(
        twitter_df,
        "twitter",
        min_support=0.1,
        min_confidence=0.1,
        min_lift=0.1,
        min_rule_occurrences=1,
        top_rules_per_antecedent=2,
    )

    ai_rules = rules[rules["antecedent_hashtag"] == "ai"]

    assert len(ai_rules) <= 2
