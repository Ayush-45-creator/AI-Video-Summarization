import os
import json
import re
from collections import Counter


# ============================================================
# .ENV LOADING (safe — no external dependency required)
# ============================================================
# services/ai_service.py → project root is two levels up.
# ============================================================

def _project_root():
    return os.path.dirname(
        os.path.dirname(
            os.path.abspath(__file__)
        )
    )


def _load_env_file():
    """
    Minimal .env reader — zero external dependencies.
    Reads KEY=VALUE lines into os.environ. Never raises.
    """
    env_path = os.path.join(
        _project_root(), ".env"
    )

    if not os.path.exists(env_path):
        return

    try:
        with open(env_path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()

                if not line or line.startswith("#"):
                    continue

                if "=" not in line:
                    continue

                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip()

                if (
                    len(value) >= 2
                    and value[0] in ('"', "'")
                    and value[-1] == value[0]
                ):
                    value = value[1:-1]

                if key and key not in os.environ:
                    os.environ[key] = value
    except Exception:
        pass


try:
    from dotenv import load_dotenv
    load_dotenv(
        os.path.join(_project_root(), ".env")
    )
except ImportError:
    _load_env_file()


# ============================================================
# GEMINI CONFIGURATION  (Phase-4b)
# ============================================================
# Primary path: Gemini 3.5 Flash-Lite (free tier ~500 RPD)
# Fallback:     rule-based extractive pipeline (unchanged +
#               improvements in this module)
# ============================================================

GEMINI_API_KEY = os.environ.get(
    "GEMINI_API_KEY", ""
).strip()

# Primary model. Override via .env with GEMINI_MODEL=...
# if Google retires this model in the future.
GEMINI_MODEL = os.environ.get(
    "GEMINI_MODEL", "gemini-3.5-flash-lite"
).strip()

# Fallback chain — tried in order if the primary returns
# 404 (model retired / not available to new users).
# "gemini-flash-lite-latest" is Google's moving alias that
# always points at the current Flash-Lite model.
GEMINI_MODEL_FALLBACKS = [
    "gemini-flash-lite-latest",
]

GEMINI_TIMEOUT_SECONDS = 60

GEMINI_MAX_INPUT_CHARS = 200_000


# ============================================================
# GEMINI SDK IMPORT (safe — no crash if missing)
# ============================================================

try:
    from google import genai
    from google.genai import types
    GEMINI_SDK_AVAILABLE = True
except ImportError:
    genai = None
    types = None
    GEMINI_SDK_AVAILABLE = False


try:
    from pydantic import BaseModel
    PYDANTIC_AVAILABLE = True
except ImportError:
    BaseModel = None
    PYDANTIC_AVAILABLE = False


# ============================================================
# STARTUP STATUS
# ============================================================

if GEMINI_API_KEY and GEMINI_SDK_AVAILABLE and PYDANTIC_AVAILABLE:
    print(f"Gemini AI enabled (model: {GEMINI_MODEL}).")
else:
    if not GEMINI_SDK_AVAILABLE:
        print(
            "Gemini SDK not installed. "
            "Install with: pip install google-genai"
        )
    if not PYDANTIC_AVAILABLE:
        print(
            "Pydantic not installed — "
            "Gemini structured output unavailable."
        )
    if not GEMINI_API_KEY:
        print(
            "GEMINI_API_KEY not configured. "
            "Rule-based pipeline will be used."
        )
    print("AI service running in RULE-BASED-ONLY mode.")


# ============================================================
# PYDANTIC MODELS FOR STRUCTURED OUTPUT
# ============================================================
# Only defined when both SDK + Pydantic are available.
# ============================================================

if GEMINI_SDK_AVAILABLE and PYDANTIC_AVAILABLE:

    class _GeminiQuizQuestion(BaseModel):
        question: str
        options: list[str]
        answer: str
        explanation: str

    class _GeminiStudyNotes(BaseModel):
        overview: str
        definitions: list[str]
        concepts: list[str]
        types: list[str]
        examples: list[str]
        important_points: list[str]
        important_terms: list[str]
        quick_revision: list[str]

    class _GeminiAIResult(BaseModel):
        summary: str
        key_points: list[str]
        topics: list[str]
        study_notes: _GeminiStudyNotes
        quiz: list[_GeminiQuizQuestion]


# ============================================================
# STOPWORDS
# ============================================================

STOPWORDS = {
    # English articles / conjunctions / prepositions
    "the", "a", "an", "and", "or", "but", "if", "then",
    "of", "to", "in", "on", "at", "by", "for", "from",
    "with", "without", "about", "into", "onto", "over",
    "under", "between", "through", "during", "before",
    "after", "above", "below", "against", "among",

    # Pronouns
    "i", "me", "my", "mine", "myself",
    "you", "your", "yours", "yourself",
    "he", "him", "his", "himself",
    "she", "her", "hers", "herself",
    "it", "its", "itself",
    "we", "us", "our", "ours", "ourselves",
    "they", "them", "their", "theirs", "themselves",

    # Verbs / auxiliaries
    "is", "are", "am", "was", "were", "be", "been",
    "being", "have", "has", "had", "having",
    "do", "does", "did", "doing",
    "will", "would", "shall", "should",
    "can", "could", "may", "might", "must",

    # Demonstratives
    "this", "that", "these", "those",

    # Question words
    "what", "when", "where", "which", "who", "whom",
    "whose", "why", "how",

    # Quantifiers
    "all", "any", "some", "many", "much", "few",
    "more", "most", "less", "least", "each", "every",
    "both", "either", "neither", "another", "other",
    "others", "such", "same",

    # Common adverbs
    "also", "very", "really", "just", "only", "even",
    "still", "already", "again", "always", "never",
    "often", "sometimes", "usually", "generally",
    "actually", "basically", "probably", "maybe",
    "perhaps", "here", "there", "now", "then",

        # Conversation
    "okay", "ok", "well", "right", "yeah", "yes", "no",
    "hello", "hi", "hey",

    # Phase-4b: contractions and weak number words — these
    # leaked into quiz distractors when the rule-based
    # fallback ran
    "it's", "i'm", "you're", "we're", "they're",
    "he's", "she's", "that's", "there's", "what's",
    "don't", "doesn't", "didn't", "won't", "can't",
    "couldn't", "shouldn't", "wouldn't",
    "isn't", "aren't", "wasn't", "weren't",
    "one", "two", "three", "four", "five",
    "first", "second", "third",
    "get", "got", "like", "just",

    # Generic nouns
    "thing", "things", "something", "anything",
    "nothing", "someone", "somebody", "everyone",
    "everybody", "people", "person",
    "way", "ways", "part", "parts",
    "kind", "kinds", "type", "types",
    "example", "examples",
    "point", "points",
    "question", "questions",
    "answer", "answers",
    "information", "content",
    "topic", "topics",
    "term", "terms",
    "concept", "concepts",

    # Presentation words
    "today", "tomorrow", "yesterday",
    "time", "times", "minute", "minutes",
    "second", "seconds",

    # Common speech verbs
    "say", "says", "said",
    "tell", "tells", "told",
    "talk", "talks", "talked",
    "think", "thinks", "thought",
    "know", "knows", "known",
    "want", "wants", "wanted",
    "need", "needs", "needed",
    "get", "gets", "got", "getting",
    "give", "gives", "gave", "given",
    "make", "makes", "made", "making",
    "take", "takes", "took", "taken",
    "put", "puts", "keep", "keeps",
    "look", "looks", "looked",
    "show", "shows", "shown",
    "use", "uses", "used", "using",
    "go", "goes", "went", "going",
    "come", "comes", "came", "coming",
    "work", "works", "worked", "working",
    "try", "tries", "tried", "trying"
}


# ============================================================
# WEAK / GENERIC WORDS
# ============================================================

WEAK_WORDS = {
    "machine",
    "machines",
    "system",
    "systems",
    "software",
    "program",
    "programs",
    "application",
    "applications",
    "process",
    "processes",
    "method",
    "methods",
    "approach",
    "approaches",
    "technique",
    "techniques",
    "information",
    "data",
    "content",
    "topic",
    "topics",
    "concept",
    "concepts",
    "term",
    "terms",
    "thing",
    "things",
    "people",
    "person",
    "example",
    "examples",
    "question",
    "questions",
    "answer",
    "answers",
    "point",
    "points",
    "video",
    "videos",
    "speaker",
    "speakers"
}


# ============================================================
# CONVERSATIONAL WORDS
# ============================================================

CONVERSATIONAL_WORDS = {
    "okay",
    "ok",
    "right",
    "well",
    "yeah",
    "hello",
    "hi",
    "hey",
    "actually",
    "basically",
    "really",
    "probably",
    "maybe",
    "perhaps",
    "just",
    "now",
    "so",
    "like",
    "you",
    "know",
    "think",
    "mean",
    "guess",
    "look",
    "listen"
}


# ============================================================
# COMMON VERB FORMS
# ============================================================

COMMON_VERBS = {
    "go", "goes", "going", "went",
    "come", "comes", "coming", "came",
    "make", "makes", "making", "made",
    "take", "takes", "taking", "took",
    "give", "gives", "giving", "gave",
    "get", "gets", "getting", "got",
    "use", "uses", "using", "used",
    "work", "works", "working", "worked",
    "show", "shows", "showing", "shown",
    "tell", "tells", "telling", "told",
    "say", "says", "saying", "said",
    "think", "thinks", "thinking", "thought",
    "know", "knows", "knowing", "known",
    "want", "wants", "wanting", "wanted",
    "need", "needs", "needing", "needed",
    "try", "tries", "trying", "tried",
    "look", "looks", "looking", "looked",
    "put", "puts", "putting",
    "keep", "keeps", "keeping",
    "start", "starts", "starting", "started",
    "remember", "remembers", "remembering",
    "understand", "understands", "understanding",
    "learn", "learns", "learning",
    "apply", "applies", "applying", "applied"
}


# ============================================================
# TECHNICAL TERMS
# ============================================================

KNOWN_TERM_PHRASES = [
    # AI / ML
    "artificial intelligence",
    "machine learning",
    "deep learning",
    "natural language processing",
    "computer vision",
    "data science",
    "data analysis",
    "neural network",
    "neural networks",
    "supervised learning",
    "unsupervised learning",
    "semi supervised learning",
    "self supervised learning",
    "reinforcement learning",

    # Algorithms
    "linear regression",
    "logistic regression",
    "decision tree",
    "random forest",
    "support vector machine",
    "k nearest neighbors",
    "principal component analysis",
    "naive bayes",

    # ML concepts
    "feature engineering",
    "feature extraction",
    "model training",
    "model evaluation",
    "training data",
    "testing data",
    "test data",
    "training dataset",
    "testing dataset",
    "classification algorithm",
    "classification model",
    "regression model",

    # AI applications
    "speech recognition",
    "voice recognition",
    "facial recognition",
    "image recognition",
    "object detection",
    "spam detection",
    "fraud detection",
    "recommendation system",
    "recommendation systems",
    "self driving cars",
    "autonomous vehicles",

    # Data
    "big data",
    "data mining",
    "data preprocessing",
    "data visualization",
    "database management",

    # Deep learning
    "convolutional neural network",
    "recurrent neural network",
    "generative ai",
    "generative artificial intelligence"
]


# ============================================================
# EDUCATIONAL PATTERNS — ENGLISH
# ============================================================

DEFINITION_PATTERNS = [
    "is defined as",
    "are defined as",
    "refers to",
    "refer to",
    "means",
    "is known as",
    "are known as",
    "is called",
    "are called",
    "can be defined as",
    "is the process of",
    "is the study of",
    "is a method of",
    "is a technique for",
    "is an approach to",
    "is the ability to"
]


# ============================================================
# EDUCATIONAL PATTERNS — HINDI / MARATHI  (Phase-4b)
# ============================================================

DEFINITION_PATTERNS_DEVANAGARI = [
    "का मतलब",
    "की परिभाषा",
    "म्हणजे",
    "यानी",
    "मतलब",
    "असे म्हणतात",
    "कहा जाता है",
    "कहते हैं",
    "जाना जाता है",
    "समझा जाता है",
    "के रूप में जाना जाता है",
]


DEFINITION_PATTERNS = (
    DEFINITION_PATTERNS + DEFINITION_PATTERNS_DEVANAGARI
)


CONCEPT_PATTERNS = [
    "focuses on",
    "focuses upon",
    "learns from",
    "learn from",
    "based on",
    "used for",
    "used to",
    "helps",
    "allows",
    "enables",
    "makes predictions",
    "make predictions",
    "makes decisions",
    "make decisions",
    "works by",
    "consists of",
    "includes",
    "contains",
    "plays a role",
    "designed to",
    "responsible for"
]


TYPE_PATTERNS = [
    "types of",
    "type of",
    "classified into",
    "classification",
    "categories of",
    "category of",
    "divided into",
    "classified as",
    "different types",
    "following types",
    "two types",
    "three types",
    "four types",
    "five types",
    "kinds of"
]


EXAMPLE_PATTERNS = [
    "for example",
    "for instance",
    "such as",
    "examples include",
    "example:",
    "e.g.",
    "applications include",
    "real world application",
    "real-world application"
]


CONVERSATIONAL_PATTERNS = [
    "you know",
    "i think",
    "i mean",
    "let's",
    "let us",
    "do you think",
    "did you know",
    "have you ever",
    "can you imagine",
    "guess what",
    "as you can see",
    "okay",
    "well,"
]


# ============================================================
# NORMALIZATION
# ============================================================

def normalize_text(text):
    """
    Clean Whisper output without changing the actual meaning.
    Devanagari and other Unicode scripts are preserved.
    """

    if not text:
        return ""

    text = str(text)

    # Whisper timestamps
    text = re.sub(
        r"\[\s*\d{1,2}:\d{2}(?:\.\d+)?\s*-->\s*"
        r"\d{1,2}:\d{2}(?:\.\d+)?\s*\]",
        " ",
        text
    )

    text = re.sub(
        r"\b\d{1,2}:\d{2}(?:\.\d+)?\s*-->\s*"
        r"\d{1,2}:\d{2}(?:\.\d+)?\b",
        " ",
        text
    )

    # Full timestamps
    text = re.sub(
        r"\b\d{1,2}:\d{2}:\d{2}\b",
        " ",
        text
    )

    # Replacement character
    text = text.replace("\ufffd", "")

    # Non-breaking spaces
    text = text.replace("\u00a0", " ")

    # Line endings
    text = text.replace("\r\n", "\n")
    text = text.replace("\r", "\n")

    # Spaces
    text = re.sub(
        r"[ \t]+",
        " ",
        text
    )

    text = re.sub(
        r"\n{3,}",
        "\n\n",
        text
    )

    return text.strip()


# ============================================================
# WORD EXTRACTION
# ============================================================

def extract_words(text):
    """
    Unicode-aware extraction.

    Supports:
    English
    Hindi
    Marathi
    Devanagari
    other Unicode alphabets

        Phase-4b fix: Added Devanagari Unicode block (U+0900–U+097F)
    to the character class. Python's word-character class (backslash-w)
    does not include combining marks (matras like ु ा ्), which caused
    Devanagari words to be split at every matra. With the range added,
    words like "सुपरवाइज्ड" now tokenize as a single word.
    """

    if not text:
        return []

    return re.findall(
        r"[^\W\d_][\w'\u0900-\u097F\-]*",
        text.lower(),
        flags=re.UNICODE
    )

# ============================================================
# SENTENCE SPLITTING
# ============================================================

def split_sentences(text):
    text = normalize_text(text)

    if not text:
        return []

    raw_sentences = re.split(
        r"(?<=[.!?।॥؟])\s+",
        text
    )

    result = []

    for sentence in raw_sentences:

        sentence = sentence.strip()

        if not sentence:
            continue

        words = extract_words(sentence)

        if len(words) < 3:
            continue

        result.append(sentence)

    return result


# ============================================================
# NORMALIZED COMPARISON
# ============================================================

def normalize_for_comparison(text):

    if not text:
        return ""

    text = text.lower()

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    text = re.sub(
        r"[^\w\s]",
        "",
        text,
        flags=re.UNICODE
    )

    return text.strip()


# ============================================================
# DUPLICATE SENTENCES
# ============================================================

def remove_duplicate_sentences(sentences):

    result = []
    seen = set()

    for sentence in sentences:

        normalized = normalize_for_comparison(
            sentence
        )

        if not normalized:
            continue

        if normalized in seen:
            continue

        seen.add(normalized)

        result.append(sentence)

    return result


# ============================================================
# VALID WORD
# ============================================================

def is_valid_word(word):

    if not word:
        return False

    word = word.lower().strip("-_'")

    if len(word) < 3:
        return False

    if word.isdigit():
        return False

    if word in STOPWORDS:
        return False

    if word in WEAK_WORDS:
        return False

    if word in CONVERSATIONAL_WORDS:
        return False

    return True


# ============================================================
# VALID TERM
# ============================================================

def is_valid_term(word):

    if not is_valid_word(word):
        return False

    word = word.lower()

    if word in COMMON_VERBS:
        return False

    if word.endswith("ing"):

        allowed = {
            "learning",
            "training",
            "programming",
            "computing",
            "engineering",
            "clustering",
            "reasoning",
            "processing",
            "networking",
            "modeling",
            "modelling"
        }

        if word not in allowed:
            return False

    return True


# ============================================================
# CONVERSATIONAL SENTENCE
# ============================================================

def is_conversational_sentence(sentence):

    if not sentence:
        return True

    lower = sentence.lower().strip()

    if "?" in sentence:
        return True

    for pattern in CONVERSATIONAL_PATTERNS:

        if pattern in lower:
            return True

    return False


# ============================================================
# WORD FREQUENCY
# ============================================================

def word_frequency(text):

    words = extract_words(text)

    valid = [
        word
        for word in words
        if is_valid_word(word)
    ]

    return Counter(valid)


# ============================================================
# PHRASE OCCURRENCES
# ============================================================

def phrase_occurrences(text, phrase):

    if not text or not phrase:
        return 0

    pattern = r"\b" + re.escape(
        phrase.lower()
    ) + r"\b"

    return len(
        re.findall(
            pattern,
            text.lower()
        )
    )


# ============================================================
# FIND MEANINGFUL PHRASES
# ============================================================

def extract_phrase_candidates(text):

    text = normalize_text(text)

    if not text:
        return []

    candidates = []

    for phrase in KNOWN_TERM_PHRASES:

        count = phrase_occurrences(
            text,
            phrase
        )

        if count > 0:

            candidates.append(
                (
                    phrase,
                    count,
                    100
                )
            )

    sentences = split_sentences(text)

    pair_counts = Counter()

    for sentence in sentences:

        words = extract_words(sentence)

        for i in range(
            len(words) - 1
        ):

            first = words[i]
            second = words[i + 1]

            if not is_valid_term(first):
                continue

            if not is_valid_term(second):
                continue

            pair = (
                first
                + " "
                + second
            )

            pair_counts[pair] += 1

    for phrase, count in pair_counts.items():

        if count < 2:
            continue

        candidates.append(
            (
                phrase,
                count,
                20
            )
        )

    triple_counts = Counter()

    for sentence in sentences:

        words = extract_words(sentence)

        for i in range(
            len(words) - 2
        ):

            group = words[i:i + 3]

            if not all(
                is_valid_term(word)
                for word in group
            ):
                continue

            phrase = " ".join(group)

            triple_counts[phrase] += 1

    for phrase, count in triple_counts.items():

        if count < 2:
            continue

        candidates.append(
            (
                phrase,
                count,
                35
            )
        )

    best = {}

    for phrase, count, base_score in candidates:

        key = phrase.lower()

        score = (
            base_score
            + min(count, 5) * 5
        )

        if (
            key not in best
            or score > best[key]
        ):

            best[key] = score

    ranked = sorted(
        best.items(),
        key=lambda item: item[1],
        reverse=True
    )

    return [
        phrase
        for phrase, _ in ranked
    ]


# ============================================================
# TERM DISPLAY
# ============================================================

def format_term(term):

    if not term:
        return ""

    term = term.strip()

    if not term:
        return ""

    abbreviations = {
        "ai": "AI",
        "ml": "ML",
        "dl": "DL",
        "nlp": "NLP",
        "cnn": "CNN",
        "rnn": "RNN",
        "ocr": "OCR",
        "sql": "SQL",
        "api": "API",
        "cpu": "CPU",
        "gpu": "GPU"
    }

    if term.lower() in abbreviations:
        return abbreviations[
            term.lower()
        ]

    if any(
        ord(char) > 127
        for char in term
    ):
        return term

    return term.title()


# ============================================================
# IMPORTANT TERMS
# ============================================================

def generate_important_terms(
    text,
    limit=12
):

    text = normalize_text(text)

    if not text:
        return []

    result = []
    used = set()

    phrases = extract_phrase_candidates(
        text
    )

    for phrase in phrases:

        if len(result) >= limit:
            break

        key = phrase.lower()

        if key in used:
            continue

        if phrase_occurrences(
            text,
            phrase
        ) <= 0:
            continue

        display = format_term(
            phrase
        )

        result.append(display)
        used.add(key)

    frequencies = word_frequency(
        text
    )

    term_scores = Counter()

    sentences = split_sentences(
        text
    )

    for sentence in sentences:

        if is_conversational_sentence(
            sentence
        ):
            continue

        words = extract_words(
            sentence
        )

        for word in words:

            if not is_valid_term(word):
                continue

            frequency = frequencies[
                word
            ]

            score = min(
                frequency,
                5
            )

            lower_sentence = (
                sentence.lower()
            )

            if any(
                pattern in lower_sentence
                for pattern in (
                    DEFINITION_PATTERNS
                    + CONCEPT_PATTERNS
                    + TYPE_PATTERNS
                )
            ):
                score += 3

            term_scores[word] += score

    ranked_terms = sorted(
        term_scores.items(),
        key=lambda item: (
            item[1],
            frequencies[item[0]]
        ),
        reverse=True
    )

    for term, _ in ranked_terms:

        if len(result) >= limit:
            break

        key = term.lower()

        if key in used:
            continue

        already_in_phrase = False

        for phrase in used:

            if " " not in phrase:
                continue

            if key in phrase.split():
                already_in_phrase = True
                break

        if already_in_phrase:
            continue

        display = format_term(
            term
        )

        result.append(display)
        used.add(key)

    return result[:limit]


# ============================================================
# SENTENCE QUALITY
# ============================================================

def sentence_quality(sentence):

    if not sentence:
        return 0

    words = extract_words(
        sentence
    )

    if not words:
        return 0

    score = 0

    count = len(words)

    if 8 <= count <= 40:
        score += 2

    elif 5 <= count <= 50:
        score += 1

    lower = sentence.lower()

    for pattern in DEFINITION_PATTERNS:

        if pattern in lower:
            score += 3

    for pattern in CONCEPT_PATTERNS:

        if pattern in lower:
            score += 2

    for pattern in TYPE_PATTERNS:

        if pattern in lower:
            score += 2

    for pattern in EXAMPLE_PATTERNS:

        if pattern in lower:
            score += 2

    if is_conversational_sentence(
        sentence
    ):
        score -= 4

    return score


# ============================================================
# SENTENCE SCORING
# ============================================================

def score_sentences(
    sentences,
    important_terms=None
):

    important_terms = (
        important_terms or []
    )

    term_set = set(
        term.lower()
        for term in important_terms
    )

    scored = []

    for index, sentence in enumerate(
        sentences
    ):

        words = extract_words(
            sentence
        )

        if not words:
            continue

        score = sentence_quality(
            sentence
        )

        for word in words:

            if word in term_set:
                score += 1

        if index < 3:
            score += 0.5

        if len(words) < 5:
            score -= 2

        if len(words) > 60:
            score -= 1

        scored.append(
            (
                score,
                index,
                sentence
            )
        )

    return scored


# ============================================================
# SUMMARY
# ============================================================

def generate_summary(
    text,
    max_sentences=6
):

    text = normalize_text(
        text
    )

    if not text:
        return (
            "No transcript available for summary."
        )

    sentences = split_sentences(
        text
    )

    sentences = remove_duplicate_sentences(
        sentences
    )

    if not sentences:
        return text[:1000]

    frequencies = word_frequency(
        text
    )

    important_words = [
        word
        for word, _ in frequencies.most_common(
            30
        )
    ]

    scored = score_sentences(
        sentences,
        important_words
    )

    scored.sort(
        key=lambda item: item[0],
        reverse=True
    )

    selected = []

    for item in scored:

        if len(selected) >= max_sentences:
            break

        sentence = item[2]

        if is_conversational_sentence(
            sentence
        ):
            continue

        selected.append(item)

    if not selected:
        selected = scored[
            :max_sentences
        ]

    selected.sort(
        key=lambda item: item[1]
    )

    return " ".join(
        item[2]
        for item in selected
    ).strip()


# ============================================================
# KEY POINTS
# ============================================================

def generate_key_points(
    text,
    limit=8
):

    text = normalize_text(
        text
    )

    if not text:
        return []

    sentences = remove_duplicate_sentences(
        split_sentences(text)
    )

    if not sentences:
        return []

    frequencies = word_frequency(
        text
    )

    important_words = [
        word
        for word, _ in frequencies.most_common(
            30
        )
    ]

    scored = score_sentences(
        sentences,
        important_words
    )

    scored.sort(
        key=lambda item: item[0],
        reverse=True
    )

    points = []
    selected_word_sets = []

    for score, _, sentence in scored:

        if len(points) >= limit:
            break

        if score < 2:
            continue

        if is_conversational_sentence(
            sentence
        ):
            continue

        words = extract_words(
            sentence
        )

        if len(words) < 6:
            continue

        word_set = set(words)

        duplicate = False

        for existing_words in selected_word_sets:

            if not existing_words:
                continue

            overlap = (
                len(
                    word_set.intersection(
                        existing_words
                    )
                )
                /
                max(
                    1,
                    min(
                        len(word_set),
                        len(existing_words)
                    )
                )
            )

            if overlap >= 0.75:
                duplicate = True
                break

        if duplicate:
            continue

        points.append(
            sentence.strip()
        )

        selected_word_sets.append(
            word_set
        )

    return points


# ============================================================
# TOPICS
# ============================================================

def generate_topics(
    text,
    limit=8
):

    text = normalize_text(
        text
    )

    if not text:
        return []

    result = []
    used = set()

    phrases = extract_phrase_candidates(
        text
    )

    for phrase in phrases:

        if len(result) >= limit:
            break

        if len(
            phrase.split()
        ) < 2:
            continue

        key = phrase.lower()

        if key in used:
            continue

        if phrase_occurrences(
            text,
            phrase
        ) <= 0:
            continue

        result.append(
            format_term(phrase)
        )

        used.add(key)

    frequencies = word_frequency(
        text
    )

    candidates = []

    for word, frequency in frequencies.items():

        if not is_valid_term(word):
            continue

        score = frequency

        for sentence in split_sentences(
            text
        ):

            if word not in extract_words(
                sentence
            ):
                continue

            lower = sentence.lower()

            if any(
                pattern in lower
                for pattern in (
                    DEFINITION_PATTERNS
                    + CONCEPT_PATTERNS
                    + TYPE_PATTERNS
                )
            ):
                score += 3

        candidates.append(
            (
                word,
                score
            )
        )

    candidates.sort(
        key=lambda item: item[1],
        reverse=True
    )

    for word, _ in candidates:

        if len(result) >= limit:
            break

        key = word.lower()

        if key in used:
            continue

        if any(
            key in phrase.split()
            for phrase in used
            if " " in phrase
        ):
            continue

        result.append(
            format_term(word)
        )

        used.add(key)

    return result[:limit]


# ============================================================
# DEFINITION DETECTION
# ============================================================

def contains_definition_pattern(
    sentence
):

    lower = sentence.lower()

    return any(
        pattern in lower
        for pattern in DEFINITION_PATTERNS
    )


def extract_definition_sentences(
    sentences
):

    definitions = []

    for sentence in sentences:

        sentence = sentence.strip()

        if not sentence:
            continue

        if is_conversational_sentence(
            sentence
        ):
            continue

        if not contains_definition_pattern(
            sentence
        ):
            continue

        words = extract_words(
            sentence
        )

        if len(words) < 6:
            continue

        if len(words) > 45:
            continue

        definitions.append(
            sentence
        )

    return remove_duplicate_sentences(
        definitions
    )[:5]


# ============================================================
# CONCEPT EXTRACTION
# ============================================================

def extract_concept_sentences(
    sentences
):

    candidates = []

    for sentence in sentences:

        if is_conversational_sentence(
            sentence
        ):
            continue

        lower = sentence.lower()

        if not any(
            pattern in lower
            for pattern in CONCEPT_PATTERNS
        ):
            continue

        words = extract_words(
            sentence
        )

        if len(words) < 7:
            continue

        if len(words) > 45:
            continue

        candidates.append(
            sentence
        )

    return remove_duplicate_sentences(
        candidates
    )[:8]


# ============================================================
# CLASSIFICATION EXTRACTION
# ============================================================

def extract_type_sentences(
    sentences
):

    candidates = []

    for sentence in sentences:

        if is_conversational_sentence(
            sentence
        ):
            continue

        lower = sentence.lower()

        if not any(
            pattern in lower
            for pattern in TYPE_PATTERNS
        ):
            continue

        words = extract_words(
            sentence
        )

        if len(words) < 5:
            continue

        candidates.append(
            sentence
        )

    return remove_duplicate_sentences(
        candidates
    )[:6]


# ============================================================
# EXAMPLE EXTRACTION
# ============================================================

def extract_example_sentences(
    sentences
):

    candidates = []

    for sentence in sentences:

        if is_conversational_sentence(
            sentence
        ):
            continue

        lower = sentence.lower()

        if not any(
            pattern in lower
            for pattern in EXAMPLE_PATTERNS
        ):
            continue

        words = extract_words(
            sentence
        )

        if len(words) < 5:
            continue

        if len(words) > 45:
            continue

        candidates.append(
            sentence
        )

    return remove_duplicate_sentences(
        candidates
    )[:6]


# ============================================================
# IMPORTANT STUDY POINTS
# ============================================================

def generate_important_study_points(
    text,
    limit=10
):

    sentences = remove_duplicate_sentences(
        split_sentences(text)
    )

    if not sentences:
        return []

    frequencies = word_frequency(
        text
    )

    important_words = [
        word
        for word, _ in frequencies.most_common(
            40
        )
    ]

    scored = score_sentences(
        sentences,
        important_words
    )

    candidates = []

    for score, index, sentence in scored:

        if score < 2:
            continue

        if is_conversational_sentence(
            sentence
        ):
            continue

        words = extract_words(
            sentence
        )

        if len(words) < 6:
            continue

        if len(words) > 50:
            continue

        candidates.append(
            (
                score,
                index,
                sentence
            )
        )

    candidates.sort(
        key=lambda item: item[0],
        reverse=True
    )

    result = []
    selected_sets = []

    for score, _, sentence in candidates:

        if len(result) >= limit:
            break

        words = set(
            extract_words(sentence)
        )

        duplicate = False

        for old_words in selected_sets:

            overlap = (
                len(
                    words.intersection(
                        old_words
                    )
                )
                /
                max(
                    1,
                    min(
                        len(words),
                        len(old_words)
                    )
                )
            )

            if overlap >= 0.75:
                duplicate = True
                break

        if duplicate:
            continue

        result.append(
            sentence.strip()
        )

        selected_sets.append(
            words
        )

    return result


# ============================================================
# QUICK REVISION
# ============================================================

def generate_quick_revision(
    definitions,
    concepts,
    types,
    examples,
    important_points,
    limit=8
):

    revision = []
    seen = set()

    def add(text, prefix=""):

        if not text:
            return

        final_text = (
            prefix + text
            if prefix
            else text
        )

        key = normalize_for_comparison(
            final_text
        )

        if not key:
            return

        if key in seen:
            return

        seen.add(key)

        revision.append(
            final_text
        )

    for item in definitions:

        if len(revision) >= limit:
            break

        add(
            item,
            "Definition: "
        )

    for item in types:

        if len(revision) >= limit:
            break

        add(item)

    for item in concepts:

        if len(revision) >= limit:
            break

        add(item)

    for item in examples:

        if len(revision) >= limit:
            break

        add(
            item,
            "Example: "
        )

    for item in important_points:

        if len(revision) >= limit:
            break

        add(item)

    return revision[:limit]


# ============================================================
# STUDY NOTES
# ============================================================

def generate_study_notes(text):

    text = normalize_text(
        text
    )

    empty_result = {
        "overview": "No content available.",
        "definitions": [],
        "concepts": [],
        "types": [],
        "examples": [],
        "important_points": [],
        "key_points": [],
        "important_terms": [],
        "quick_revision": []
    }

    if not text:
        return empty_result

    print("  ├─ Extracting study sentences...")

    sentences = remove_duplicate_sentences(
        split_sentences(text)
    )

    if not sentences:

        return {
            **empty_result,
            "overview": "No readable study content available."
        }

    print("  ├─ Extracting accurate definitions...")

    definitions = extract_definition_sentences(sentences)

    print("  ├─ Extracting main concepts...")

    concepts = extract_concept_sentences(sentences)

    print("  ├─ Extracting actual classifications...")

    types = extract_type_sentences(sentences)

    print("  ├─ Extracting examples and applications...")

    examples = extract_example_sentences(sentences)

    print("  ├─ Selecting important study points...")

    important_points = generate_important_study_points(
        text,
        limit=10
    )

    print("  ├─ Extracting important terminology...")

    important_terms = generate_important_terms(
        text,
        limit=12
    )

    print("  ├─ Creating study overview...")

    overview_parts = []

    for item in definitions:

        if len(overview_parts) >= 2:
            break

        overview_parts.append(item)

    for item in concepts:

        if len(overview_parts) >= 3:
            break

        if normalize_for_comparison(item) in {
            normalize_for_comparison(x)
            for x in overview_parts
        }:
            continue

        overview_parts.append(item)

    if overview_parts:
        overview = " ".join(overview_parts)
    else:
        overview = generate_summary(
            text,
            max_sentences=3
        )

    print("  ├─ Creating quick revision...")

    quick_revision = generate_quick_revision(
        definitions=definitions,
        concepts=concepts,
        types=types,
        examples=examples,
        important_points=important_points,
        limit=8
    )

    print("  └─ Study notes completed.")

    return {
        "overview": overview,
        "definitions": definitions,
        "concepts": concepts,
        "types": types,
        "examples": examples,
        "important_points": important_points,
        "key_points": important_points,
        "important_terms": important_terms,
        "quick_revision": quick_revision
    }


# ============================================================
# QUIZ HELPERS
# ============================================================

def clean_answer(answer):

    if not answer:
        return ""

    return answer.strip(
        ".,;:!?()[]{}\"'“”‘’"
    )


def is_good_quiz_answer(answer):

    if not answer:
        return False

    words = extract_words(answer)

    if not words:
        return False

    if len(words) == 1:
        word = words[0]
        if not is_valid_term(word):
            return False

    for word in words:

        if word in STOPWORDS:
            continue

        if word in CONVERSATIONAL_WORDS:
            return False

    return True


# ============================================================
# ANSWER CANDIDATES
# ============================================================

def find_answer_candidates(
    sentence,
    frequencies
):

    words = extract_words(sentence)

    candidates = []

    for word in words:

        if not is_valid_term(word):
            continue

        if frequencies[word] < 1:
            continue

        candidates.append(word)

    result = []
    seen = set()

    for candidate in candidates:

        key = candidate.lower()

        if key in seen:
            continue

        seen.add(key)
        result.append(candidate)

    return result


# ============================================================
# MAKE QUESTION
# ============================================================

def make_blank_question(
    sentence,
    answer
):

    pattern = re.compile(
        r"\b" + re.escape(answer) + r"\b",
        flags=re.IGNORECASE
    )

    question = pattern.sub(
        "_____",
        sentence,
        count=1
    )

    if question == sentence:
        return None

    if question.count("_____") != 1:
        return None

    return question


# ============================================================
# QUESTION VALIDATION
# ============================================================

def validate_quiz_question(
    question
):

    if not question:
        return False

    if question.count("_____") != 1:
        return False

    words = extract_words(question)

    if len(words) < 7:
        return False

    return True


# ============================================================
# DISTRACTORS
# ============================================================

def select_distractors(
    answer,
    sentence,
    frequencies,
    limit=3
):

    answer_lower = answer.lower()

    sentence_words = set(
        extract_words(sentence)
    )

    candidates = []

    for word, frequency in frequencies.most_common():

        word_lower = word.lower()

        if word_lower == answer_lower:
            continue

        if word_lower in sentence_words:
            continue

        if not is_good_quiz_answer(word):
            continue

        length_difference = abs(
            len(word) - len(answer)
        )

        if length_difference > 10:
            continue

        candidates.append(
            (
                word,
                frequency
            )
        )

    if len(candidates) < limit:

        candidates = []

        for word, frequency in frequencies.most_common():

            word_lower = word.lower()

            if word_lower == answer_lower:
                continue

            if not is_good_quiz_answer(word):
                continue

            candidates.append(
                (
                    word,
                    frequency
                )
            )

    result = []
    seen = set()

    for word, _ in candidates:

        key = word.lower()

        if key in seen:
            continue

        if key == answer_lower:
            continue

        result.append(word)
        seen.add(key)

        if len(result) >= limit:
            break

    return result


# ============================================================
# QUIZ
# ============================================================
# Phase-4b — each question now includes "explanation" set to
# the original source sentence.
# ============================================================

def generate_quiz(
    text,
    number_of_questions=5
):

    text = normalize_text(text)

    if not text:
        return []

    sentences = remove_duplicate_sentences(
        split_sentences(text)
    )

    if not sentences:
        return []

    frequencies = word_frequency(text)

    if len(frequencies) < 4:
        return []

    important_words = [
        word
        for word, _ in frequencies.most_common(40)
    ]

    scored = score_sentences(
        sentences,
        important_words
    )

    scored.sort(
        key=lambda item: item[0],
        reverse=True
    )

    questions = []

    used_answers = set()
    used_questions = set()

    for score, _, sentence in scored:

        if len(questions) >= number_of_questions:
            break

        if score < 2:
            continue

        if is_conversational_sentence(sentence):
            continue

        candidates = find_answer_candidates(
            sentence,
            frequencies
        )

        candidates.sort(
            key=lambda word: (
                -frequencies[word],
                -len(word)
            )
        )

        for answer in candidates:

            if len(questions) >= number_of_questions:
                break

            answer = clean_answer(answer)

            answer_key = answer.lower()

            if answer_key in used_answers:
                continue

            question_text = make_blank_question(
                sentence,
                answer
            )

            if not validate_quiz_question(question_text):
                continue

            normalized_question = normalize_for_comparison(
                question_text
            )

            if normalized_question in used_questions:
                continue

            distractors = select_distractors(
                answer=answer,
                sentence=sentence,
                frequencies=frequencies,
                limit=3
            )

            if len(distractors) < 3:
                continue

            options = [
                answer,
                distractors[0],
                distractors[1],
                distractors[2]
            ]

            normalized_options = [
                option.lower()
                for option in options
            ]

            if len(set(normalized_options)) != 4:
                continue

            questions.append(
                {
                    "question": question_text,
                    "options": options,
                    "answer": answer,
                    "explanation": sentence
                }
            )

            used_answers.add(answer_key)
            used_questions.add(normalized_question)

            break

    return questions


# ============================================================
# STATISTICS
# ============================================================

def generate_statistics(text):

    text = normalize_text(text)

    words = extract_words(text)
    sentences = split_sentences(text)
    unique_words = set(words)

    if not words:
        return {
            "word_count": 0,
            "sentence_count": 0,
            "unique_word_count": 0,
            "reading_time_minutes": 0
        }

    reading_time = max(
        1,
        round(len(words) / 200)
    )

    return {
        "word_count": len(words),
        "sentence_count": len(sentences),
        "unique_word_count": len(unique_words),
        "reading_time_minutes": reading_time
    }


# ============================================================
# EMPTY RESULT
# ============================================================

def empty_ai_result():

    return {
        "summary": "No transcript available.",
        "key_points": [],
        "topics": [],
        "study_notes": {
            "overview": "No transcript available.",
            "definitions": [],
            "concepts": [],
            "types": [],
            "examples": [],
            "important_points": [],
            "key_points": [],
            "important_terms": [],
            "quick_revision": []
        },
        "quiz": [],
        "quiz_available": False,
        "statistics": {
            "word_count": 0,
            "sentence_count": 0,
            "unique_word_count": 0,
            "reading_time_minutes": 0
        }
    }


# ============================================================
# GEMINI PROMPT BUILDER  (Phase-4b)
# ============================================================

def _build_gemini_prompt(text):
    """
    Build the single-call Gemini prompt.
    """
    return (
        "You are an AI study assistant. Convert the following "
        "lecture transcript into structured study materials.\n"
        "\n"
        "STRICT RULES:\n"
        "1. Use ONLY information that appears in the transcript. "
        "Do NOT invent facts, definitions, or examples.\n"
        "2. Write ALL output in the SAME LANGUAGE as the transcript. "
        "If the transcript is in Hindi or Marathi, output must be in "
        "Hindi or Marathi (Devanagari script). If English, output in "
        "English.\n"
        "3. Summary must be a real synthesis in 3-6 sentences — do "
        "not just copy sentences verbatim.\n"
        "4. Quiz questions must test UNDERSTANDING, not just word "
        "recall. Avoid fill-in-the-blank style questions.\n"
        "5. Each quiz question must have EXACTLY 4 options, and the "
        "`answer` field must EXACTLY match one of those 4 options "
        "(identical spelling, case-insensitive comparison).\n"
        "6. Each quiz `explanation` must reference what in the "
        "transcript supports the answer (1-2 sentences).\n"
        "7. If the transcript has no quiz-worthy content, return an "
        "empty quiz list.\n"
        "8. If the transcript has no clear definitions, return an "
        "empty definitions list (do not fabricate).\n"
        "\n"
        "TRANSCRIPT:\n"
        "-----\n"
        f"{text}\n"
        "-----"
    )


# ============================================================
# GEMINI RESULT VALIDATION  (Phase-4b)
# ============================================================

def _as_str_list(value):
    """Coerce a value to a list of non-empty stripped strings."""
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        s = str(item).strip()
        if s:
            out.append(s)
    return out


def _validate_gemini_result(data):
    """
    Validate + normalize Gemini's structured output.

    Returns a normalized dict in the same shape as the
    rule-based pipeline (minus statistics — orchestrator fills).
    Returns None if the shape is too broken to use.
    """
    if not isinstance(data, dict):
        return None

    summary = str(data.get("summary", "")).strip()

    key_points = _as_str_list(data.get("key_points", []))
    topics = _as_str_list(data.get("topics", []))

    raw_notes = data.get("study_notes", {})
    if not isinstance(raw_notes, dict):
        raw_notes = {}

    important_points = _as_str_list(
        raw_notes.get("important_points", [])
    )

    study_notes = {
        "overview": str(
            raw_notes.get("overview", "")
        ).strip() or summary,
        "definitions": _as_str_list(
            raw_notes.get("definitions", [])
        ),
        "concepts": _as_str_list(
            raw_notes.get("concepts", [])
        ),
        "types": _as_str_list(
            raw_notes.get("types", [])
        ),
        "examples": _as_str_list(
            raw_notes.get("examples", [])
        ),
        "important_points": important_points,
        "key_points": list(important_points),
        "important_terms": _as_str_list(
            raw_notes.get("important_terms", [])
        ),
        "quick_revision": _as_str_list(
            raw_notes.get("quick_revision", [])
        ),
    }

    raw_quiz = data.get("quiz", [])
    quiz = []

    if isinstance(raw_quiz, list):
        for item in raw_quiz:
            if not isinstance(item, dict):
                continue

            question = str(item.get("question", "")).strip()
            options = _as_str_list(item.get("options", []))
            answer = str(item.get("answer", "")).strip()
            explanation = str(item.get("explanation", "")).strip()

            if not question:
                continue

            if len(options) != 4:
                continue

            matched_answer = None
            for opt in options:
                if opt.casefold() == answer.casefold():
                    matched_answer = opt
                    break

            if matched_answer is None:
                continue

            quiz.append({
                "question": question,
                "options": options,
                "answer": matched_answer,
                "explanation": explanation,
            })

    return {
        "summary": summary,
        "key_points": key_points,
        "topics": topics,
        "study_notes": study_notes,
        "quiz": quiz,
        "quiz_available": len(quiz) > 0,
        "statistics": {},
    }


# ============================================================
# GEMINI PROCESSING  (primary path)
# ============================================================
# Tries GEMINI_MODEL first, then each entry in
# GEMINI_MODEL_FALLBACKS if the primary returns 404.
# Returns normalized dict on success, None on ANY failure.
# Never raises — caller falls back to rule-based.
# ============================================================

def _generate_with_gemini(text):
    """
    Try Gemini. Returns a dict with study materials, or None.

    Model chain:
      1. GEMINI_MODEL (default: gemini-3.5-flash-lite)
      2. GEMINI_MODEL_FALLBACKS (default: gemini-flash-lite-latest)

    Retry policy:
      - On transient errors (503, 500, 502, 504, 429, timeout,
        connection errors): sleep with backoff and retry the
        same model up to MAX_RETRIES times.
      - On 404 (model retired / not available to new users):
        immediately move to the next model in the chain.
      - On 400 / 401 (auth, bad request): stop — fall back
        to rule-based immediately.
    """

    import time

    # --------------------------------------------------------
    # GUARD 1 — API key configured
    # --------------------------------------------------------

    if not GEMINI_API_KEY:
        print("Gemini: no API key — skipping cloud path.")
        return None

    # --------------------------------------------------------
    # GUARD 2 — SDK + Pydantic available
    # --------------------------------------------------------

    if not GEMINI_SDK_AVAILABLE:
        print("Gemini: SDK not installed — skipping cloud path.")
        return None

    if not PYDANTIC_AVAILABLE:
        print("Gemini: Pydantic not available — skipping cloud path.")
        return None

    # --------------------------------------------------------
    # GUARD 3 — Transcript not too large
    # --------------------------------------------------------

    if len(text) > GEMINI_MAX_INPUT_CHARS:
        print(
            f"Gemini: transcript too long "
            f"({len(text)} chars > {GEMINI_MAX_INPUT_CHARS}) — "
            f"skipping cloud path."
        )
        return None

    # --------------------------------------------------------
    # Model chain — primary first, then fallbacks
    # --------------------------------------------------------

    models_to_try = [GEMINI_MODEL] + [
        name for name in GEMINI_MODEL_FALLBACKS
        if name != GEMINI_MODEL
    ]

    prompt = _build_gemini_prompt(text)

    # Retry policy for transient errors
    MAX_RETRIES = 3
    BACKOFF_BASE_SECONDS = 2  # 2s, 4s, 8s

    # Transient markers we want to retry on
    TRANSIENT_MARKERS = (
        "503", "UNAVAILABLE",
        "500", "INTERNAL",
        "502", "BAD_GATEWAY",
        "504", "DEADLINE",
        "429", "RESOURCE_EXHAUSTED",
        "timeout", "Timeout", "TIMEOUT",
        "Connection", "connection",
    )

    # --------------------------------------------------------
    # Try each model in the chain
    # --------------------------------------------------------

    for model_name in models_to_try:

        for attempt in range(1, MAX_RETRIES + 1):

            try:
                print(
                    f"Gemini: sending transcript "
                    f"({len(text)} chars) to {model_name} "
                    f"(attempt {attempt}/{MAX_RETRIES})..."
                )

                client = genai.Client(api_key=GEMINI_API_KEY)

                config = types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_GeminiAIResult,
                    temperature=0.2,
                    max_output_tokens=8192,
                )

                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=config,
                )

                # --------------------------------------------
                # Parse response — prefer `parsed`, fall back to text
                # --------------------------------------------

                parsed = getattr(response, "parsed", None)

                if parsed is not None:
                    if hasattr(parsed, "model_dump"):
                        data = parsed.model_dump()
                    else:
                        data = dict(parsed)
                else:
                    raw_text = getattr(response, "text", None)
                    if not raw_text:
                        print(
                            f"Gemini ({model_name}): empty response."
                        )
                        return None
                    data = json.loads(raw_text)

                # --------------------------------------------
                # Validate + normalize
                # --------------------------------------------

                normalized = _validate_gemini_result(data)

                if normalized is None:
                    print(
                        f"Gemini ({model_name}): "
                        f"response validation failed."
                    )
                    return None

                return normalized

            except Exception as error:
                message = str(error)
                print(
                    f"Gemini error ({model_name}, "
                    f"attempt {attempt}): {message}"
                )

                # --------------------------------------------
                # 404 → model retired / not available to new
                # users → move to the next model immediately.
                # --------------------------------------------

                if "404" in message or "NOT_FOUND" in message:
                    break  # break inner retry loop → try next model

                # --------------------------------------------
                # Auth / bad request errors → don't retry.
                # --------------------------------------------

                if (
                    "401" in message
                    or "UNAUTHENTICATED" in message
                    or "400" in message
                    or "INVALID_ARGUMENT" in message
                    or "API_KEY_INVALID" in message
                ):
                    return None

                # --------------------------------------------
                # Transient errors → retry with backoff.
                # --------------------------------------------

                is_transient = any(
                    marker in message
                    for marker in TRANSIENT_MARKERS
                )

                if is_transient and attempt < MAX_RETRIES:
                    wait_seconds = (
                        BACKOFF_BASE_SECONDS * (2 ** (attempt - 1))
                    )
                    print(
                        f"Gemini: transient error — "
                        f"retrying in {wait_seconds}s..."
                    )
                    time.sleep(wait_seconds)
                    continue

                # Retries exhausted for this model → try
                # next model in the chain, if any.
                break

    return None

# ============================================================
# RULE-BASED PIPELINE  (fallback path)
# ============================================================

def _generate_with_rules(text):

    print("Generating summary...")

    summary = generate_summary(
        text,
        max_sentences=6
    )

    print("Generating accurate key points...")

    key_points = generate_key_points(
        text,
        limit=8
    )

    print("Extracting important topics...")

    topics = generate_topics(
        text,
        limit=8
    )

    print("Generating study notes...")

    study_notes = generate_study_notes(text)

    print("Generating transcript-grounded quiz...")

    quiz = generate_quiz(
        text,
        number_of_questions=5
    )

    quiz_available = (
        isinstance(quiz, list)
        and len(quiz) > 0
    )

    if quiz_available:
        print(
            "Quiz generated successfully: "
            f"{len(quiz)} question(s)"
        )
    else:
        print("Quiz not generated.")
        print(
            "Reason: insufficient suitable "
            "transcript-grounded information."
        )

    print("Generating statistics...")

    statistics = generate_statistics(text)

    return {
        "summary": summary,
        "key_points": key_points,
        "topics": topics,
        "study_notes": study_notes,
        "quiz": quiz,
        "quiz_available": quiz_available,
        "statistics": statistics,
    }


# ============================================================
# MAIN ENTRY POINT  (orchestrator)
# ============================================================
# Signature unchanged — app.py needs ZERO edits.
# ============================================================

def process_with_ai(text):
    """
    Generate structured study materials from a transcript.

    Primary:  Gemini 3.5 Flash-Lite (abstractive summary,
              synthesized notes, conceptual quiz, explanations)
    Fallback: rule-based extractive pipeline (offline,
              deterministic, transcript-grounded)

    Signature unchanged from Phase 2.
    """

    text = normalize_text(text)

    if not text:
        return empty_ai_result()

    print()
    print("=" * 60)
    print("PHASE 2 AI PROCESSING")
    print("=" * 60)

    print(f"Trying Gemini ({GEMINI_MODEL})...")

    result = _generate_with_gemini(text)

    if result is None:
        print(
            "Gemini unavailable or failed. "
            "Using rule-based pipeline."
        )
        result = _generate_with_rules(text)

    if not result.get("statistics"):
        result["statistics"] = generate_statistics(text)

    print()
    print("Phase 2 processing completed.")
    print("=" * 60)

    return result