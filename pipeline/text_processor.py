from __future__ import annotations

import re
from html import unescape
from typing import Any

import emoji


URL_PATTERN = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
HASHTAG_PATTERN = re.compile(r"(?<![\w#])#([\w]+)", re.UNICODE)
MENTION_PATTERN = re.compile(r"(?<![\w@])@([A-Za-z0-9_.-]+)")
NON_ALNUM_SPACE_PATTERN = re.compile(r"[^a-z0-9\s]")
WHITESPACE_PATTERN = re.compile(r"\s+")


CONTRACTION_TRANSLATIONS = {
    "can't": "cannot",
    "cant": "cannot",
    "won't": "will not",
    "wont": "will not",
    "don't": "do not",
    "dont": "do not",
    "didn't": "did not",
    "didnt": "did not",
    "isn't": "is not",
    "isnt": "is not",
    "aren't": "are not",
    "arent": "are not",
    "wasn't": "was not",
    "wasnt": "was not",
    "weren't": "were not",
    "werent": "were not",
    "i'm": "i am",
    "im": "i am",
    "it's": "it is",
    "its": "it is",
    "that's": "that is",
    "thats": "that is",
    "there's": "there is",
    "theres": "there is",
    "you're": "you are",
    "youre": "you are",
    "we're": "we are",
    "were": "we are",
    "they're": "they are",
    "theyre": "they are",
}


SLANG_TRANSLATIONS = {
    # conversational English
    "fr fr": "for real",
    "fr": "for real",
    "ngl": "not going to lie",
    "tbh": "to be honest",
    "imo": "in my opinion",
    "imho": "in my honest opinion",
    "idk": "i do not know",
    "btw": "by the way",
    "rn": "right now",
    "asap": "as soon as possible",
    "fyi": "for your information",
    "lol": "laughing",
    "lmao": "laughing",
    "rofl": "laughing",
    "smh": "disappointed",
    "omg": "surprised",
    "wtf": "surprised",
    "bruh": "bro",
    "broo": "bro",
    "u": "you",
    "ur": "your",
    "pls": "please",
    "plz": "please",
    "ppl": "people",
    "gr8": "great",
    "lit": "great",
    "goat": "greatest",
    "op": "overpowered",
    "sus": "suspicious",
    "mid": "average",
    "meh": "average",
    "trash": "bad",
    "garbage": "bad",
    "scammy": "bad",
    "scam": "fraud",

    # Indian / Hinglish market context
    "badiya": "great",
    "badhiya": "great",
    "accha": "good",
    "acha": "good",
    "mast": "great",
    "zabardast": "excellent",
    "jhakaas": "excellent",
    "dhansu": "excellent",
    "bekaar": "bad",
    "bakwas": "bad",
    "ghatiya": "bad",
    "faltu": "bad",
    "paisa vasool": "worth the money",
    "value for money": "worth the money",
    "sasta": "cheap",
    "mehenga": "expensive",
    "mahinga": "expensive",
    "jugaad": "workaround",
    "timepass": "casual",
}


def clean_social_text(raw_text: str) -> str:
    text = "" if raw_text is None else str(raw_text)

    text = unescape(text)
    text = HTML_TAG_PATTERN.sub(" ", text)
    text = URL_PATTERN.sub(" ", text)
    text = MENTION_PATTERN.sub(" ", text)
    text = HASHTAG_PATTERN.sub(r"\1", text)
    text = _decode_emojis(text)

    text = text.replace("’", "'").replace("`", "'")
    text = text.lower()

    text = _replace_dictionary_terms(text, CONTRACTION_TRANSLATIONS)
    text = NON_ALNUM_SPACE_PATTERN.sub(" ", text)
    text = WHITESPACE_PATTERN.sub(" ", text).strip()

    text = _replace_dictionary_terms(text, SLANG_TRANSLATIONS)
    text = WHITESPACE_PATTERN.sub(" ", text).strip()

    return text


def extract_meta_features(raw_text: str) -> dict[str, int | float]:
    text = "" if raw_text is None else str(raw_text)

    char_count = len(text)
    uppercase_count = sum(1 for character in text if character.isupper())
    emoji_count = count_emojis(text)

    uppercase_ratio = (
        round((uppercase_count / char_count) * 100, 2)
        if char_count > 0
        else 0.0
    )

    emoji_density = (
        round(emoji_count / char_count, 4)
        if char_count > 0
        else 0.0
    )

    return {
        "char_count": char_count,
        "uppercase_count": uppercase_count,
        "uppercase_ratio": uppercase_ratio,
        "emoji_count": emoji_count,
        "emoji_density": emoji_density,
    }


def extract_hashtags(raw_text: str) -> list[str]:
    text = "" if raw_text is None else str(raw_text)
    return _unique_lowercase(HASHTAG_PATTERN.findall(text))


def extract_mentions(raw_text: str) -> list[str]:
    text = "" if raw_text is None else str(raw_text)
    return _unique_lowercase(MENTION_PATTERN.findall(text))


def count_emojis(raw_text: str) -> int:
    text = "" if raw_text is None else str(raw_text)
    return len(emoji.emoji_list(text))


def calculate_uppercase_ratio(raw_text: str) -> float:
    return float(extract_meta_features(raw_text)["uppercase_ratio"])


def _decode_emojis(text: str) -> str:
    decoded = emoji.demojize(
        text,
        delimiters=(" ", " "),
        language="en",
    )
    decoded = decoded.replace("_", " ")
    decoded = decoded.replace("-", " ")
    return decoded


def _replace_dictionary_terms(
    text: str,
    translations: dict[str, str],
) -> str:
    for source in sorted(
        translations,
        key=lambda value: len(value.split()),
        reverse=True,
    ):
        target = translations[source]
        pattern = re.compile(
            rf"(?<!\w){re.escape(source)}(?!\w)",
            re.IGNORECASE,
        )
        text = pattern.sub(target, text)

    return text


def _unique_lowercase(values: list[Any]) -> list[str]:
    unique_values: list[str] = []
    seen: set[str] = set()

    for value in values:
        normalized = str(value).strip().lstrip("#@").lower()

        if normalized and normalized not in seen:
            seen.add(normalized)
            unique_values.append(normalized)

    return unique_values