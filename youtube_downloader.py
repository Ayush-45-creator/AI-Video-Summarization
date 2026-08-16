import os
import uuid
import yt_dlp


UPLOAD_FOLDER = "uploads"

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def download_youtube_video(url):

    print("\n========================================")
    print("YOUTUBE DOWNLOAD")
    print("========================================")
    print("URL:", url)
    print("========================================")

    unique_id = uuid.uuid4().hex

    output_template = os.path.join(
        UPLOAD_FOLDER,
        f"youtube_{unique_id}.%(ext)s"
    )

    ydl_opts = {
        "format": "18",
        "outtmpl": output_template,
        "noplaylist": True,
        "quiet": False,
        "no_warnings": False,
    }

    try:

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:

            info = ydl.extract_info(
                url,
                download=True
            )

            downloaded_file = ydl.prepare_filename(info)

            # Format 18 is normally mp4
            if os.path.exists(downloaded_file):
                video_path = downloaded_file

            else:
                base, _ = os.path.splitext(downloaded_file)

                possible_mp4 = base + ".mp4"

                if os.path.exists(possible_mp4):
                    video_path = possible_mp4

                else:
                    raise FileNotFoundError(
                        "Downloaded YouTube video could not be located."
                    )

        print("\n----------------------------------------")
        print("YouTube download completed.")
        print("Video:", video_path)
        print("----------------------------------------\n")

        return video_path

    except Exception as e:

        print("\n========================================")
        print("YOUTUBE DOWNLOAD ERROR")
        print("========================================")
        print(str(e))
        print("========================================\n")

        raise Exception(
            f"YouTube download failed: {str(e)}"
        )