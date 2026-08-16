import os
import subprocess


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
                "FFmpeg failed to extract audio."
            )

        if not os.path.exists(audio_path):

            raise RuntimeError(
                "Audio file was not created."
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