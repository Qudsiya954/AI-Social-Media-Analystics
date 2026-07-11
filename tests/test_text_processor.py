from ingestion.schemas import NormalizedPost, Platform
from pipeline.text_processor import (
    clean_social_text,
    extract_hashtags,
    extract_mentions,
    extract_meta_features,
)


def test_clean_social_text_normalizes_noise_slang_and_emoji() -> None:
    raw_text = (
        "FR FR @brand this phone is BADiYA 🔥!!! "
        "Visit https://example.com #Launch &amp; trash?"
    )

    cleaned = clean_social_text(raw_text)

    assert "for real" in cleaned
    assert "great" in cleaned
    assert "fire" in cleaned
    assert "bad" in cleaned
    assert "http" not in cleaned
    assert "@brand" not in cleaned
    assert "#" not in cleaned
    assert "trash" not in cleaned


def test_extract_meta_features_uses_raw_text() -> None:
    raw_text = "WOW 🔥 ok"

    features = extract_meta_features(raw_text)

    assert features["char_count"] == len(raw_text)
    assert features["emoji_count"] == 1
    assert features["uppercase_ratio"] == round((3 / len(raw_text)) * 100, 2)
    assert features["emoji_density"] == round(1 / len(raw_text), 4)


def test_hashtag_and_mention_extraction() -> None:
    raw_text = "Hello @User_1 this is #Launch and #Launch again"

    assert extract_mentions(raw_text) == ["user_1"]
    assert extract_hashtags(raw_text) == ["launch"]


def test_normalized_post_routes_through_text_processor() -> None:
    raw_text = "FR this is TRASH 💀 #Bad @support"

    post = NormalizedPost(
        source_post_id="test-1",
        platform=Platform.TWITTER,
        raw_text=raw_text,
    )

    assert "for real" in post.cleaned_text
    assert "bad" in post.cleaned_text
    assert "skull" in post.cleaned_text
    assert post.hashtags == ["bad"]
    assert post.mentions == ["support"]
    assert post.char_count == len(raw_text)
    assert post.emoji_count == 1