import whisper
import os


# ============================================================
# .ENV LOADING (safe — no dependency required)
# ============================================================

def _load_env_file():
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
    load_dotenv()
except ImportError:
    _load_env_file()


# ============================================================
# GROQ CONFIGURATION
# ============================================================

GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()

# Phase-4b — switched from whisper-large-v3-turbo to the full
# whisper-large-v3 model. Free on Groq's Free Plan, better accuracy
# for code-switched Hindi/English and fewer hallucination loops.
GROQ_MODEL = "whisper-large-v3"

GROQ_TIMEOUT_SECONDS = 30

GROQ_MAX_FILE_SIZE_MB = 25

# Phase-4b — bilingual prompt to guide Whisper's style and
# punctuation. Does NOT force one script for Hinglish (Whisper
# still transcribes phonetically) but reduces repetition loops
# and improves Devanagari usage for Hindi words.
GROQ_PROMPT = (
    "Hindi-English educational or meditation lecture. "
    "Transcribe accurately. Use Devanagari script for Hindi "
    "and Latin script for English words. Do not invent words "
    "or repeat phrases during silence."
)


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
# LOCAL WHISPER MODEL (fallback — unchanged)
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
    try:
        return os.path.getsize(path) / (1024 * 1024)
    except OSError:
        return None


# ============================================================
# GROQ TRANSCRIPTION (primary)
# ============================================================

def _transcribe_with_groq(audio_path):
    if not GROQ_API_KEY:
        print("Groq: no API key — skipping cloud path.")
        return None

    if not GROQ_SDK_AVAILABLE:
        print("Groq: SDK not installed — skipping cloud path.")
        return None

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
                prompt=GROQ_PROMPT,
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

def _transcribe_local(audio_path):
    print("----------------------------------------")
    print("Starting Whisper transcription...")
    print(f"Audio: {audio_path}")
    print("----------------------------------------")

    try:
        audio = whisper.load_audio(audio_path)
        audio = whisper.pad_or_trim(audio)
        mel = whisper.log_mel_spectrogram(audio).to(model.device)

        _, probabilities = model.detect_language(mel)
        detected_language = max(probabilities, key=probabilities.get)

        print(f"Detected language: {detected_language}")

        result = model.transcribe(
            audio_path,
            language=detected_language,
            task="transcribe",
            fp16=False,
            verbose=True,
            temperature=0,
            condition_on_previous_text=False
        )

        transcript = result.get("text", "").strip()

        if not transcript:
            raise RuntimeError("Whisper returned an empty transcript.")

        print("----------------------------------------")
        print("Transcription completed.")
        print(f"Detected language: {detected_language}")
        print("----------------------------------------")

        return transcript

    except Exception as e:
        print("----------------------------------------")
        print("Whisper Error:", e)
        print("----------------------------------------")
        raise RuntimeError(f"Transcription failed: {e}")


# ============================================================
# MAIN ENTRY POINT (signature unchanged)
# ============================================================

def transcribe_audio(audio_path):
    if not os.path.exists(audio_path):
        raise FileNotFoundError(
            f"Audio file not found: {audio_path}"
        )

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

    print("----------------------------------------")
    print("Groq unavailable or failed.")
    print("Falling back to local Whisper...")
    print("----------------------------------------")

    return _transcribe_local(audio_path)