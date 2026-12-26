import re
import unicodedata


# ============================================================
# FILLER CATEGORIES  (Phase-4b — Moderate cleaning policy)
# ============================================================
# Three categories instead of one flat list:
#
#   UNCONDITIONAL_FILLERS  → pure vocalizations, safe to remove
#                             anywhere in the text.
#   PARENTHETICAL_FILLERS  → discourse markers removed ONLY when
#                             they appear in clear filler positions
#                             (between commas, after sentence-end,
#                             at line start before a comma, etc.).
#   HINDI_MARATHI_HESITATIONS → standalone Devanagari hesitation
#                             words removed anywhere (word-bounded).
#
# Ambiguous words like "right", "well", "actually", "basically",
# "literally" are parenthetical-only so meaning is preserved when
# they act as content ("the right answer", "well-defined",
# "actually correct").
# ============================================================

UNCONDITIONAL_FILLERS = [
    # Pure English vocalizations — safe to remove anywhere
    "um",
    "uh",
    "uhh",
    "umm",
    "er",
    "erm",
    "err",
    "ehm",
    "ah",
    "ahh",
    "eh",
    "hmm",
    "hmmm",
    "mm",
    "mmm",
    "mhm",
    "ahem",
]


PARENTHETICAL_FILLERS = [
    # Multi-word English discourse markers (longest first matters)
    "you know what",
    "you know",
    "i mean",
    "sort of",
    "kind of",
    "you see",

    # Single-word English discourse markers (removed only in
    # clear filler position; kept when used as content)
    "basically",
    "actually",
    "literally",
    "well",
    "right",
    "okay",
    "ok",

    # Hindi / Marathi discourse markers (romanized)
    "matlab",
    "yaani",
    "mhanje",

    # Hindi / Marathi discourse markers (Devanagari)
    "मतलब",
    "यानी",
    "म्हणजे",
]


HINDI_MARATHI_HESITATIONS = [
    # Standalone Devanagari hesitation words — removed anywhere
    # (word-bounded, so आप / आना / आज stay untouched)
    "आ",
]


# ============================================================
# FUNCTION WORDS (for repeated-word collapse rule)
# ============================================================
# Function words collapse fully (2+ → 1).
# Content words collapse only at 3+ (3+ → 2), preserving
# emphasis such as "no no" or "very very".
# ============================================================

FUNCTION_WORDS = {
    "the", "a", "an",
    "is", "are", "was", "were",
    "of", "in", "on", "to", "for",
    "and", "or",
    "that", "this", "it",
    "be", "been", "being",
    "have", "has", "had",
    "do", "does", "did",
    "at", "by", "from", "with",
    "as", "but", "if", "so",
}


# ============================================================
# ABBREVIATIONS (for sentence-capitalization safety)
# ============================================================
# When a period follows one of these words, we do NOT capitalize
# the next word (protects "Dr. Smith", "e.g. next", "fig. 3").
# ============================================================

ABBREVIATIONS = {
    # Titles
    "dr", "mr", "mrs", "ms", "prof",
    # Common
    "vs", "etc",
    # References / figures
    "fig", "eq", "ref", "vol", "eds", "ed",
    # Months
    "jan", "feb", "mar", "apr", "jun", "jul", "aug",
    "sep", "sept", "oct", "nov", "dec",
    # Multi-period abbreviations
    "u.s", "u.k", "u.n", "u.s.a",
    # Latin
    "e.g", "i.e",
    # Times with periods
    "a.m", "p.m",
}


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
# NOTE: The `\b\d{1,2}:\d{2}:\d{2}\b` pattern was REMOVED in
# Phase-4b because it over-matched legitimate spoken times
# such as "the exam is at 10:30:00".
# ============================================================

TIMESTAMP_PATTERNS = [
    # [00:00.000 --> 00:04.500]
    r"\[\s*\d{1,2}:\d{2}(?:\.\d+)?\s*-->\s*\d{1,2}:\d{2}(?:\.\d+)?\s*\]",

    # 00:00.000 --> 00:04.500
    r"\b\d{1,2}:\d{2}(?:\.\d+)?\s*-->\s*\d{1,2}:\d{2}(?:\.\d+)?\b",

    # [00:00]
    r"\[\s*\d{1,2}:\d{2}\s*\]",
]


# ============================================================
# HELPER — BUILD FILLER ALTERNATION PATTERN
# ============================================================

def _build_filler_pattern(fillers):
    """
    Build a regex alternation for a list of filler words.

    Multi-word fillers ("you know") become "you\\s+know" so
    extra whitespace between words is handled.

    Longest fillers are tried first so "you know what" matches
    before "you know".
    """

    sorted_fillers = sorted(fillers, key=len, reverse=True)

    parts = []

    for filler in sorted_fillers:
        escaped = r"\s+".join(
            re.escape(word) for word in filler.split()
        )
        parts.append(escaped)

    return "|".join(parts)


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
# REMOVE FILLER PHRASES  (Phase-4b — three-category removal)
# ============================================================

def remove_filler_phrases(text):
    """
    Remove fillers per the Moderate cleaning policy:

    - Unconditional fillers: vocalizations removed anywhere.
    - Parenthetical fillers: removed only in clear filler
      positions (between commas, before sentence end, at line
      start with comma, or after a sentence-end punctuation).
    - Hindi/Marathi hesitations: standalone Devanagari words.

    Meaning-bearing use of ambiguous words ("right answer",
    "well-defined", "actually correct") is preserved.
    """

    if not text:
        return ""

    # --------------------------------------------------------
    # 1. UNCONDITIONAL FILLERS — remove anywhere (word-bounded)
    # --------------------------------------------------------

    if UNCONDITIONAL_FILLERS:

        pattern = _build_filler_pattern(UNCONDITIONAL_FILLERS)

        text = re.sub(
            r"(?<!\w)(?:" + pattern + r")(?!\w)",
            " ",
            text,
            flags=re.IGNORECASE | re.UNICODE
        )

    # --------------------------------------------------------
    # 2. PARENTHETICAL FILLERS — remove only in clear positions
    # --------------------------------------------------------

    if PARENTHETICAL_FILLERS:

        para = _build_filler_pattern(PARENTHETICAL_FILLERS)

        # Position A — ", filler," → ","
        text = re.sub(
            r",\s*(?:" + para + r")\s*,",
            ",",
            text,
            flags=re.IGNORECASE | re.UNICODE
        )

        # Position B — ", filler." (or ! ? ।) → punctuation
        text = re.sub(
            r",\s*(?:" + para + r")\s*([.!?।])",
            r"\1",
            text,
            flags=re.IGNORECASE | re.UNICODE
        )

        # Position C — start of line "filler, " → ""
        text = re.sub(
            r"(?m)^\s*(?:" + para + r")\s*,\s*",
            "",
            text,
            flags=re.IGNORECASE | re.UNICODE
        )

        # Position D — ". filler, " → ". "
        text = re.sub(
            r"([.!?।])\s*(?:" + para + r")\s*,\s*",
            r"\1 ",
            text,
            flags=re.IGNORECASE | re.UNICODE
        )

        # Position E — ". filler." (double punctuation) → ". "
        text = re.sub(
            r"([.!?।])\s*(?:" + para + r")\s*([.!?।])",
            r"\1 ",
            text,
            flags=re.IGNORECASE | re.UNICODE
        )

        # Position F — ", filler" at end of line → ""
        text = re.sub(
            r",\s*(?:" + para + r")\s*$",
            "",
            text,
            flags=re.IGNORECASE | re.UNICODE | re.MULTILINE
        )

    # --------------------------------------------------------
    # 3. HINDI / MARATHI HESITATIONS — standalone Devanagari
    # --------------------------------------------------------

    for word in HINDI_MARATHI_HESITATIONS:

        text = re.sub(
            r"(?<!\w)" + re.escape(word) + r"(?!\w)",
            " ",
            text,
            flags=re.UNICODE
        )

    return text


# ============================================================
# REMOVE ORPHAN PUNCTUATION  (Phase-4b — new)
# ============================================================
# Cleans up leftover punctuation after filler removal:
#   ", ."   → "."
#   ". ,"   → "."
#   "?  ,"  → "?"
#   ",,"    → ","
#   leading/trailing comma on a line → removed
# ============================================================

def remove_orphan_punctuation(text):
    """
    Remove punctuation artifacts left behind by filler removal.
    """

    if not text:
        return ""

    # Terminator followed by comma → terminator only
    text = re.sub(
        r"([.!?।])\s*,",
        r"\1",
        text
    )

    # Comma followed by terminator → terminator only
    text = re.sub(
        r",\s*([.!?।])",
        r"\1",
        text
    )

    # Leading comma at start of line
    text = re.sub(
        r"(?m)^\s*,\s*",
        "",
        text
    )

    # Trailing comma at end of line
    text = re.sub(
        r"(?m)\s*,\s*$",
        "",
        text
    )

    # Multiple commas → single comma
    text = re.sub(
        r",(?:\s*,)+",
        ",",
        text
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
# REMOVE REPEATED WORDS  (Phase-4b — function vs content rule)
# ============================================================
# Function word (the, is, a, ...)     → 2+ collapse to 1
# Content word (no, very, yes, ...)   → 3+ collapse to 2
#                                       (2 kept — may be emphasis)
# ============================================================

def remove_repeated_words(text):
    """
    Collapse obvious Whisper repetitions.

    Rules:
        Function word  the the / the the the     → "the"
        Content word   no no  (2)                → "no no"  (kept)
        Content word   no no no  (3+)            → "no no"

    Preserves meaningful emphasis while fixing accidental
    duplicates like "the the" and "is is".
    """

    if not text:
        return ""

    # --------------------------------------------------------
    # 1. Function words — collapse 2+ consecutive to 1
    # --------------------------------------------------------

    if FUNCTION_WORDS:

        function_alt = "|".join(
            sorted(FUNCTION_WORDS, key=len, reverse=True)
        )

        function_pattern = re.compile(
            r"\b(" + function_alt + r")(?:\s+\1\b)+",
            flags=re.IGNORECASE | re.UNICODE
        )

        text = function_pattern.sub(
            r"\1",
            text
        )

    # --------------------------------------------------------
    # 2. Content words — collapse 3+ consecutive to 2
    # --------------------------------------------------------

    content_pattern = re.compile(
        r"\b([^\W\d_][\w'-]*)(?:\s+\1\b){2,}",
        flags=re.IGNORECASE | re.UNICODE
    )

    text = content_pattern.sub(
        r"\1 \1",
        text
    )

    return text


# ============================================================
# REMOVE REPEATED SHORT PHRASES  (kept, but DISABLED in pipeline)
# ============================================================
# Phase-4b: this function was too aggressive for educational
# transcripts — it removed intentional repetition used by
# lecturers for emphasis. The function is preserved here for
# reference and possible opt-in use, but is NOT called from
# clean_text().
# ============================================================

def remove_repeated_phrases(text):
    """
    Remove obvious repeated short phrases.

    NOTE: Disabled in the Phase-4b pipeline — retained for
    backward compatibility and possible opt-in use.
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
# FIX PUNCTUATION SPACING  (Phase-4b — time-safe colon)
# ============================================================

def fix_punctuation_spacing(text):
    """
    Improve punctuation spacing while preserving
    English and Devanagari text.

    A colon between two digits ("10:30", "3:2") is treated
    as part of the token, not as punctuation.
    """

    if not text:
        return ""

    # Remove spaces before punctuation
    text = re.sub(
        r"\s+([,;:!?।॥])",
        r"\1",
        text
    )

    # Add missing space after punctuation — skip when the
    # punctuation is a colon sitting between two digits.
    def _add_space_after_punct(match):

        punct = match.group(1)
        next_char = match.group(2)
        start = match.start()
        source = match.string

        if punct == ":":
            if (
                next_char.isdigit()
                and start > 0
                and source[start - 1].isdigit()
            ):
                return match.group(0)

        return punct + " " + next_char

    text = re.sub(
        r"([,;:!?।॥])([^\s\n])",
        _add_space_after_punct,
        text
    )

    # Devanagari danda — explicit (Phase-4b clarity)
    text = re.sub(
        r"([।॥])([^\s\n])",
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
# CAPITALIZE SENTENCES  (Phase-4b — new)
# ============================================================
# Capitalizes the first ASCII lowercase letter after sentence
# terminators (. ! ? ।) when followed by space + lowercase letter.
#
# Protects:
#   - Abbreviations (Dr., Mr., etc., fig., e.g., a.m., ...)
#   - Uppercase single-letter initials (J. Smith)
#   - Decimals (3.14) — never matched because pattern requires
#     whitespace after the period
#   - Devanagari text (no case — untouched)
# ============================================================

def capitalize_sentences(text):
    """
    Capitalize the first letter of each sentence for ASCII text.

    Protects:
        - Abbreviations (Dr., Mr., fig., e.g., a.m., ...)
        - Uppercase single-letter initials (J. Smith)
    """

    if not text:
        return ""

    # --------------------------------------------------------
    # Capitalize the first ASCII lowercase letter of the
    # whole transcript (start of document).
    # --------------------------------------------------------

    for index, char in enumerate(text):

        if "a" <= char <= "z":
            text = text[:index] + char.upper() + text[index + 1:]
            break

        if "A" <= char <= "Z":
            break

        if char.isalpha():
            break

    # --------------------------------------------------------
    # Capitalize after sentence terminators
    # --------------------------------------------------------

    def _capitalize_after(match):

        terminator = match.group(1)
        spaces = match.group(2)
        letter = match.group(3)

        if terminator == ".":

            start = match.start()
            source = match.string

            # NOTE: We do NOT skip on digit-before-period.
            # A decimal like 3.14 never matches this pattern
            # because the pattern requires whitespace after the
            # period (3.14 has a digit, not whitespace).
            # So "5. i think" IS a sentence boundary and should
            # be capitalized.

            # Extract word before period
            k = start - 1
            while k >= 0 and (
                source[k].isalnum() or source[k] in ".-"
            ):
                k -= 1
            word = source[k + 1:start]

            if word.lower().rstrip(".") in ABBREVIATIONS:
                return match.group(0)

            # Single-uppercase-letter initial (e.g. "J. Smith")
            # Lowercase single letters (c, a, i) are usually
            # variables — allow capitalization.
            if (
                len(word) <= 2
                and word.isalpha()
                and word.isupper()
            ):
                return match.group(0)

        return terminator + spaces + letter.upper()

    pattern = re.compile(r"([.!?।])(\s+)([a-z])")

    text = pattern.sub(
        _capitalize_after,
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
    Main transcript cleaning pipeline (Phase-4b — Moderate policy).

    Pipeline:
        1.  Unicode normalization
        2.  Timestamp removal
        3.  Whisper artifact removal
        4.  Line normalization
        5.  Filler removal (3 categories, position-aware)
        6.  Orphan punctuation cleanup
        7.  Repeated-word collapse (function vs content)
            [ repeated-phrase removal DISABLED — too aggressive ]
        8.  Space normalization
        9.  Punctuation cleanup
        10. Punctuation spacing
        11. Sentence capitalization
        12. Final cleanup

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

    # 5. Fillers (three-category, position-aware)
    text = remove_filler_phrases(text)

    # 6. Orphan punctuation (post-filler cleanup)
    text = remove_orphan_punctuation(text)

    # 7. Repeated words (function vs content rule)
    text = remove_repeated_words(text)

    # 8. Repeated phrases — DISABLED in Phase-4b
    #    (was: text = remove_repeated_phrases(text))
    #    Removed intentional repetition used for emphasis
    #    in educational transcripts.

    # 9. Spaces
    text = normalize_spaces(text)

    # 10. Punctuation
    text = normalize_punctuation(text)

    # 11. Punctuation spacing
    text = fix_punctuation_spacing(text)

    # 12. Sentence capitalization
    text = capitalize_sentences(text)

    # 13. Final cleanup
    text = final_cleanup(text)

    return text