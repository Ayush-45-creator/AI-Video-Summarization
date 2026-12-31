import os
import subprocess


# ============================================================
# FRIENDLY FFMPEG ERROR MAPPING (Phase-4b Module 6)
# ============================================================

def _friendly_ffmpeg_error(stderr):
    """
    Map common FFmpeg error text to user-friendly messages.
    Technical details remain in the console log.
    """

    text = (stderr or "").lower()

    if (
        "does not contain any stream" in text
        or "output file does not contain any stream" in text
        or "matches no streams" in text
        or "stream map '0:a' matches no streams" in text
    ):
        return (
            "This video has no audio track. "
            "Please use a video with sound."
        )

    if (
        "invalid data found" in text
        or "moov atom not found" in text
        or "could not find codec parameters" in text
        or "error while decoding" in text
        or "invalid nal unit" in text
    ):
        return (
            "This video file appears to be corrupted "
            "or unsupported."
        )

    if (
        "no such file or directory" in text
        or "cannot open" in text
        or "failed to open" in text
    ):
        return "Video file could not be read."

    if "permission denied" in text:
        return (
            "Permission denied while reading or writing "
            "files."
        )

    if "no space left" in text:
        return (
            "Not enough disk space to extract audio."
        )

    return (
        "Could not extract audio from this video. "
        "The file may be corrupted or use an unsupported "
        "format."
    )


# ============================================================
# EXTRACT AUDIO
# ============================================================

def extract_audio(video_path):

    if not os.path.exists(video_path):
        raise FileNotFoundError(
            f"Video file not found: {video_path}"
        )

    audio_folder = "audio"
    os.makedirs(audio_folder, exist_ok=True)

    filename = os.path.splitext(
        os.path.basename(video_path)
    )[0]

    audio_path = os.path.join(
        audio_folder,
        filename + ".wav"
    )

    print("----------------------------------------")
    print("Extracting audio...")
    print(f"Video: {video_path}")
    print("----------------------------------------")

    try:

        command = [
            "ffmpeg",
            "-y",
            "-i",
            video_path,
            "-vn",
            "-acodec",
            "pcm_s16le",
            "-ar",
            "16000",
            "-ac",
            "1",
            audio_path
        ]

        print("Running FFmpeg...")

        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )

        if result.returncode != 0:

            print("FFmpeg error:")
            print(result.stderr)

            raise RuntimeError(
                _friendly_ffmpeg_error(result.stderr)
            )

        if not os.path.exists(audio_path):

            raise RuntimeError(
                "Audio file was not created. "
                "The video may have no usable audio."
            )

        print("----------------------------------------")
        print("Audio extraction completed.")
        print(f"Audio: {audio_path}")
        print("----------------------------------------")

        return audio_path

    except FileNotFoundError:

        raise RuntimeError(
            "FFmpeg was not found. "
            "Install FFmpeg and add it to PATH."
        )