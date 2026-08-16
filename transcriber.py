import whisper
import os


print("Loading Whisper model...")

MODEL_NAME = "small"

model = whisper.load_model(MODEL_NAME)

print("Whisper model loaded successfully.")


def transcribe_audio(audio_path):

    if not os.path.exists(audio_path):
        raise FileNotFoundError(
            f"Audio file not found: {audio_path}"
        )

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