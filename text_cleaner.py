import re
import unicodedata


# ============================================================
# FILLER WORDS / SPEECH NOISE
# ============================================================

FILLER_PHRASES = [
    # English conversational fillers
    "you know what",
    "you know",
    "i mean",
    "i think",
    "sort of",
    "kind of",
    "you see",
    "basically",
    "actually",
    "literally",
    "right",
    "okay",
    "ok",
    "well",

    # Common speech fillers
    "um",
    "uh",
    "erm",
    "hmm",
    "mm",
    "ah",
    "uhh",
    "umm",
]


# ============================================================
# WHISPER / TRANSCRIPTION ARTIFACTS
# ============================================================

UNWANTED_PATTERNS = [
    r"\[BLANK_AUDIO\]",
    r"\[MUSIC\]",
    r"\(music\)",
    r"\[NO_AUDIO\]",
    r"\[SILENCE\]",
]


# ============================================================
# TIMESTAMP PATTERNS
# ============================================================

TIMESTAMP_PATTERNS = [
    # [00:00.000 --> 00:04.500]
    r"\[\s*\d{1,2}:\d{2}(?:\.\d+)?\s*-->\s*\d{1,2}:\d{2}(?:\.\d+)?\s*\]",

    # 00:00.000 --> 00:04.500
    r"\b\d{1,2}:\d{2}(?:\.\d+)?\s*-->\s*\d{1,2}:\d{2}(?:\.\d+)?\b",

    # [00:00]
    r"\[\s*\d{1,2}:\d{2}\s*\]",

    # 00:00:00
    r"\b\d{1,2}:\d{2}:\d{2}\b",
]


# ============================================================
# UNICODE NORMALIZATION
# ============================================================

def normalize_unicode(text):
    """
    Normalize Unicode while preserving:
    - English
    - Hindi
    - Marathi
    - Devanagari
    - Other Unicode scripts
    """

    if not text:
        return ""

    text = unicodedata.normalize("NFC", str(text))

    # Remove replacement character
    text = text.replace("\ufffd", "")

    # Normalize non-breaking spaces
    text = text.replace("\u00a0", " ")

    return text


# ============================================================
# REMOVE TIMESTAMPS
# ============================================================

def remove_timestamps(text):
    """
    Remove common timestamp formats.
    """

    if not text:
        return ""

    for pattern in TIMESTAMP_PATTERNS:
        text = re.sub(
            pattern,
            " ",
            text,
            flags=re.IGNORECASE
        )

    return text


# ============================================================
# REMOVE TRANSCRIPTION ARTIFACTS
# ============================================================

def remove_transcription_artifacts(text):
    """
    Remove common Whisper/audio artifacts.
    """

    if not text:
        return ""

    for pattern in UNWANTED_PATTERNS:
        text = re.sub(
            pattern,
            " ",
            text,
            flags=re.IGNORECASE
        )

    return text


# ============================================================
# NORMALIZE LINE BREAKS
# ============================================================

def normalize_line_breaks(text):
    """
    Normalize Windows/Linux line endings.
    """

    if not text:
        return ""

    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    # Remove spaces around line breaks
    text = re.sub(
        r"[ \t]*\n[ \t]*",
        "\n",
        text
    )

    # Maximum two consecutive line breaks
    text = re.sub(
        r"\n{3,}",
        "\n\n",
        text
    )

    return text


# ============================================================
# REMOVE FILLER PHRASES
# ============================================================

def remove_filler_phrases(text):
    """
    Remove common conversational fillers.

    Educational content is otherwise preserved.
    """

    if not text:
        return ""

    # Longer phrases first
    phrases = sorted(
        FILLER_PHRASES,
        key=len,
        reverse=True
    )

    for phrase in phrases:

        pattern = (
            r"(?<!\w)"
            + re.escape(phrase)
            + r"(?!\w)"
        )

        text = re.sub(
            pattern,
            " ",
            text,
            flags=re.IGNORECASE
        )

    return text


# ============================================================
# NORMALIZE SPACES
# ============================================================

def normalize_spaces(text):
    """
    Normalize excessive spaces while preserving
    line breaks.
    """

    if not text:
        return ""

    lines = []

    for line in text.split("\n"):

        line = line.strip()

        if not line:
            continue

        line = re.sub(
            r"[ \t]+",
            " ",
            line
        )

        lines.append(line)

    return "\n".join(lines)


# ============================================================
# REMOVE REPEATED WORDS
# ============================================================

def remove_repeated_words(text):
    """
    Remove obvious Whisper repetitions.

    Example:
        the the the model
        ->
        the the model

    Two repetitions are intentionally retained.
    """

    if not text:
        return ""

    pattern = re.compile(
        r"\b([^\W\d_][\w'-]*)"
        r"(?:\s+\1){2,}\b",
        flags=re.IGNORECASE | re.UNICODE
    )

    def replacement(match):

        word = match.group(1)

        return f"{word} {word}"

    return pattern.sub(
        replacement,
        text
    )


# ============================================================
# REMOVE REPEATED SHORT PHRASES
# ============================================================

def remove_repeated_phrases(text):
    """
    Remove obvious repeated short phrases.

    Example:
        machine learning is important
        machine learning is important

    becomes one occurrence.

    Only relatively short phrases are considered.
    """

    if not text:
        return ""

    lines = text.split("\n")
    cleaned_lines = []

    for line in lines:

        words = line.split()

        if len(words) < 8:
            cleaned_lines.append(line)
            continue

        changed = True

        while changed:

            changed = False

            max_phrase_length = min(
                8,
                len(words) // 2
            )

            for phrase_length in range(
                max_phrase_length,
                2,
                -1
            ):

                found = False

                for start in range(
                    0,
                    len(words) - (phrase_length * 2) + 1
                ):

                    first = words[
                        start:
                        start + phrase_length
                    ]

                    second_start = (
                        start + phrase_length
                    )

                    second = words[
                        second_start:
                        second_start + phrase_length
                    ]

                    normalized_first = [
                        re.sub(
                            r"[^\w'-]",
                            "",
                            word.lower()
                        )
                        for word in first
                    ]

                    normalized_second = [
                        re.sub(
                            r"[^\w'-]",
                            "",
                            word.lower()
                        )
                        for word in second
                    ]

                    if (
                        normalized_first
                        and normalized_first
                        == normalized_second
                    ):

                        words = (
                            words[:start]
                            + first
                            + words[
                                second_start
                                + phrase_length:
                            ]
                        )

                        changed = True
                        found = True

                        break

                if found:
                    break

        cleaned_lines.append(
            " ".join(words)
        )

    return "\n".join(cleaned_lines)


# ============================================================
# PUNCTUATION CLEANUP
# ============================================================

def normalize_punctuation(text):
    """
    Normalize excessive punctuation.
    """

    if not text:
        return ""

    # !!!!! -> !
    text = re.sub(
        r"!{2,}",
        "!",
        text
    )

    # ???? -> ?
    text = re.sub(
        r"\?{2,}",
        "?",
        text
    )

    # ..... -> ...
    text = re.sub(
        r"\.{4,}",
        "...",
        text
    )

    # ,,,, -> ,
    text = re.sub(
        r",{2,}",
        ",",
        text
    )

    # Repeated danda
    text = re.sub(
        r"।{2,}",
        "।",
        text
    )

    return text


# ============================================================
# FIX PUNCTUATION SPACING
# ============================================================

def fix_punctuation_spacing(text):
    """
    Improve punctuation spacing while preserving
    English and Devanagari text.
    """

    if not text:
        return ""

    # Remove spaces before punctuation
    text = re.sub(
        r"\s+([,;:!?।॥])",
        r"\1",
        text
    )

    # Add missing space after punctuation
    text = re.sub(
        r"([,;:!?।॥])([^\s\n])",
        r"\1 \2",
        text
    )

    # Brackets
    text = re.sub(
        r"\(\s+",
        "(",
        text
    )

    text = re.sub(
        r"\s+\)",
        ")",
        text
    )

    return text


# ============================================================
# REMOVE EMPTY LINES
# ============================================================

def remove_empty_lines(text):
    """
    Remove unnecessary empty lines.
    """

    if not text:
        return ""

    lines = []

    for line in text.split("\n"):

        line = line.strip()

        if line:
            lines.append(line)

    return "\n".join(lines)


# ============================================================
# FINAL CLEANUP
# ============================================================

def final_cleanup(text):
    """
    Final safe cleanup.
    """

    if not text:
        return ""

    text = normalize_spaces(text)

    text = normalize_punctuation(text)

    text = fix_punctuation_spacing(text)

    text = remove_empty_lines(text)

    return text.strip()


# ============================================================
# MAIN CLEANING FUNCTION
# ============================================================

def clean_text(text):
    """
    Main transcript cleaning pipeline.

    Performs:
        1. Unicode normalization
        2. Timestamp removal
        3. Whisper artifact removal
        4. Line normalization
        5. Filler removal
        6. Repeated word removal
        7. Repeated phrase removal
        8. Space normalization
        9. Punctuation cleanup

    Does NOT:
        - translate
        - summarize
        - rewrite educational content
        - call APIs
        - use an LLM
    """

    if not text:
        return ""

    # 1. Unicode
    text = normalize_unicode(text)

    # 2. Timestamps
    text = remove_timestamps(text)

    # 3. Whisper artifacts
    text = remove_transcription_artifacts(text)

    # 4. Line breaks
    text = normalize_line_breaks(text)

    # 5. Fillers
    text = remove_filler_phrases(text)

    # 6. Repeated words
    text = remove_repeated_words(text)

    # 7. Repeated phrases
    text = remove_repeated_phrases(text)

    # 8. Spaces
    text = normalize_spaces(text)

    # 9. Punctuation
    text = normalize_punctuation(text)

    # 10. Punctuation spacing
    text = fix_punctuation_spacing(text)

    # 11. Final cleanup
    text = final_cleanup(text)

    return text