import whisper
import os


# ============================================================
# .ENV LOADING (safe — no dependency required)
# ============================================================
# Loads GROQ_API_KEY (and any other vars) from project-root
# ".env". If python-dotenv is installed, uses it; otherwise
# falls back to a minimal manual reader. Never raises.
# ============================================================

def _load_env_file():
    """
    Minimal .env file reader — zero external dependencies.

    Reads KEY=VALUE lines from the project-root .env into
    os.environ. Existing environment variables are NOT
    overwritten. Lines starting with '#' are ignored.
    Surrounding quotes on values are stripped.
    """
    env_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        ".env"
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

                # Strip surrounding quotes
                if (
                    len(value) >= 2
                    and value[0] in ('"', "'")
                    and value[-1] == value[0]
                ):
                    value = value[1:-1]

                if key and key not in os.environ:
                    os.environ[key] = value
    except Exception:
        # Never crash on .env parse issues
        pass


try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    _load_env_file()


# ============================================================
# GROQ CONFIGURATION
# ============================================================
# Primary transcription path — Groq Whisper API (free tier).
# Falls back automatically to local Whisper on any failure.
# ============================================================

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()

GROQ_MODEL = "whisper-large-v3-turbo"

GROQ_TIMEOUT_SECONDS = 30

GROQ_MAX_FILE_SIZE_MB = 25


# ============================================================
# GROQ SDK (safe import — no crash if missing)
# ============================================================

try:
    from groq import Groq
    GROQ_SDK_AVAILABLE = True
except ImportError:
    Groq = None
    GROQ_SDK_AVAILABLE = False


# ============================================================
# LOCAL WHISPER MODEL
# ============================================================
# Loaded once at import — kept exactly as it was before.
# ============================================================

print("Loading Whisper model...")

MODEL_NAME = "small"

model = whisper.load_model(MODEL_NAME)

print("Whisper model loaded successfully.")


# ============================================================
# STARTUP STATUS
# ============================================================

if GROQ_API_KEY and GROQ_SDK_AVAILABLE:
    print(f"Groq Whisper enabled (model: {GROQ_MODEL}).")
else:
    if not GROQ_SDK_AVAILABLE:
        print(
            "Groq SDK not installed. "
            "Install with: pip install groq"
        )
    if not GROQ_API_KEY:
        print(
            "GROQ_API_KEY not configured. "
            "Local Whisper will be used."
        )
    print("Running in LOCAL-ONLY transcription mode.")


# ============================================================
# HELPER — FILE SIZE IN MB
# ============================================================

def _file_size_mb(path):
    """
    Return file size in megabytes, or None if unavailable.
    """
    try:
        return os.path.getsize(path) / (1024 * 1024)
    except OSError:
        return None


# ============================================================
# GROQ TRANSCRIPTION (primary)
# ============================================================
# Returns transcript string on success, None on ANY failure.
# Never raises — the caller falls back to local Whisper.
# ============================================================

def _transcribe_with_groq(audio_path):
    """
    Try Groq Whisper API.

    Returns:
        str   — transcript on success
        None  — on any failure (missing key, SDK missing,
                file too large, rate limit, network error,
                timeout, auth error, empty result)
    """

    # --------------------------------------------------------
    # GUARD 1 — API key configured?
    # --------------------------------------------------------

    if not GROQ_API_KEY:
        print("Groq: no API key — skipping cloud path.")
        return None

    # --------------------------------------------------------
    # GUARD 2 — SDK installed?
    # --------------------------------------------------------

    if not GROQ_SDK_AVAILABLE:
        print("Groq: SDK not installed — skipping cloud path.")
        return None

    # --------------------------------------------------------
    # GUARD 3 — File size within Groq's 25 MB limit?
    # --------------------------------------------------------

    size_mb = _file_size_mb(audio_path)

    if size_mb is None:
        print(
            "Groq: could not determine file size — "
            "skipping cloud path."
        )
        return None

    if size_mb > GROQ_MAX_FILE_SIZE_MB:
        print(
            f"Groq: file is {size_mb:.1f} MB "
            f"(limit {GROQ_MAX_FILE_SIZE_MB} MB) — "
            f"skipping cloud path."
        )
        return None

    # --------------------------------------------------------
    # CALL GROQ
    # --------------------------------------------------------

    try:
        print(
            f"Groq: sending audio ({size_mb:.1f} MB) "
            f"to {GROQ_MODEL}..."
        )

        client = Groq(
            api_key=GROQ_API_KEY,
            timeout=GROQ_TIMEOUT_SECONDS,
            max_retries=0,
        )

        with open(audio_path, "rb") as audio_file:
            response = client.audio.transcriptions.create(
                model=GROQ_MODEL,
                file=audio_file,
            )

        text = (getattr(response, "text", "") or "").strip()

        if not text:
            print("Groq: returned empty transcript.")
            return None

        return text

    except Exception as error:
        print(f"Groq error: {error}")
        return None


# ============================================================
# LOCAL WHISPER TRANSCRIPTION (fallback — unchanged)
# ============================================================
# This is your existing logic, byte-for-byte. Any change here
# would alter the fallback path behavior — do not touch.
# ============================================================

def _transcribe_local(audio_path):
    """
    Local Whisper transcription (fallback path).
    """

    print("----------------------------------------")
    print("Starting Whisper transcription...")
    print(f"Audio: {audio_path}")
    print("----------------------------------------")

    try:

        # Load audio through Whisper
        audio = whisper.load_audio(audio_path)

        # Force a consistent 30-second padded audio representation
        audio = whisper.pad_or_trim(audio)

        # Make log-Mel spectrogram
        mel = whisper.log_mel_spectrogram(
            audio
        ).to(model.device)

        # Detect language
        _, probabilities = model.detect_language(
            mel
        )

        detected_language = max(
            probabilities,
            key=probabilities.get
        )

        print(
            f"Detected language: {detected_language}"
        )

        # Transcribe the COMPLETE audio.
        #
        # Do not force English.
        # This preserves the spoken language.
        result = model.transcribe(
            audio_path,
            language=detected_language,
            task="transcribe",
            fp16=False,
            verbose=True,
            temperature=0,
            condition_on_previous_text=False
        )

        transcript = result.get(
            "text",
            ""
        ).strip()

        if not transcript:
            raise RuntimeError(
                "Whisper returned an empty transcript."
            )

        print("----------------------------------------")
        print("Transcription completed.")
        print(
            f"Detected language: {detected_language}"
        )
        print("----------------------------------------")

        return transcript

    except Exception as e:

        print("----------------------------------------")
        print("Whisper Error:", e)
        print("----------------------------------------")

        raise RuntimeError(
            f"Transcription failed: {e}"
        )


# ============================================================
# MAIN ENTRY POINT (signature unchanged)
# ============================================================
# Orchestrator:
#   1. Validate path
#   2. Try Groq (primary)
#   3. Fall back to local Whisper on any failure
#
# Same signature as before — app.py needs ZERO edits.
# ============================================================

def transcribe_audio(audio_path):
    """
    Transcribe an audio file.

    Primary:  Groq Whisper API (fast, accurate, free tier)
    Fallback: Local Whisper (offline, always available)

    Returns:
        str  — transcript text

    Raises:
        FileNotFoundError — if audio_path does not exist
        RuntimeError      — if BOTH Groq and local Whisper fail
    """

    # --------------------------------------------------------
    # VALIDATE PATH
    # --------------------------------------------------------

    if not os.path.exists(audio_path):
        raise FileNotFoundError(
            f"Audio file not found: {audio_path}"
        )

    # --------------------------------------------------------
    # PRIMARY — GROQ
    # --------------------------------------------------------

    print("----------------------------------------")
    print("Trying Groq Whisper (cloud)...")
    print(f"Audio: {audio_path}")
    print("----------------------------------------")

    transcript = _transcribe_with_groq(audio_path)

    if transcript:
        print("----------------------------------------")
        print("Groq transcription completed.")
        print("----------------------------------------")
        return transcript

    # --------------------------------------------------------
    # FALLBACK — LOCAL WHISPER
    # --------------------------------------------------------

    print("----------------------------------------")
    print("Groq unavailable or failed.")
    print("Falling back to local Whisper...")
    print("----------------------------------------")

    return _transcribe_local(audio_path)