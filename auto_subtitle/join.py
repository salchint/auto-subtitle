"""Join several videos into one, one after the other.

Videos that match in every way (as clips filmed one after the other with the
same phone usually do) are joined in a moment without changing them. Others are
converted to the size, frame rate and sound of the first video, with black bars
where the shape differs; that takes a while. So do videos that are shortened,
as copying could only cut at the next key frame.

Each video is given as its path, or as (path, seconds cut off at the start,
seconds cut off at the end).
"""
import os
import subprocess
from fractions import Fraction

import ffmpeg

from .burn import MP4_AUDIO_CODECS, video_size

SAMPLE_RATE = 48000
FALLBACK_FPS = Fraction(30)


def _streams(path: str):
    info = ffmpeg.probe(path)
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    return info, video, audio


def rotation(stream: dict) -> int:
    rotate = stream.get("tags", {}).get("rotate") or next(
        (d.get("rotation") for d in stream.get("side_data_list", []) if "rotation" in d), 0)
    return round(float(rotate)) % 360


def _fingerprint(path: str):
    """What has to be the same in all videos to join them without converting."""
    _, video, audio = _streams(path)
    return (
        tuple(video.get(key) for key in ("codec_name", "profile", "width", "height", "pix_fmt",
                                         "sample_aspect_ratio", "r_frame_rate", "time_base")),
        rotation(video),
        audio and tuple(audio.get(key) for key in ("codec_name", "sample_rate", "channels")),
    )


def can_copy(paths: list) -> bool:
    """Whether the videos can be joined as they are, without converting them."""
    first = _fingerprint(paths[0])
    if any(_fingerprint(path) != first for path in paths[1:]):
        return False
    video_codec, _, audio = first[0][0], first[1], first[2]
    return video_codec in ("h264", "hevc") and (audio is None or audio[0] in MP4_AUDIO_CODECS)


def frame_rate(stream: dict) -> Fraction:
    for key in ("avg_frame_rate", "r_frame_rate"):
        try:
            rate = Fraction(stream.get(key, "0/0"))
        except (ValueError, ZeroDivisionError):
            continue
        if 1 <= rate <= 120:
            return rate
    return FALLBACK_FPS


def _parts(videos: list) -> list:
    return [(video, 0, 0) if isinstance(video, str) else tuple(video) for video in videos]


def join_command(videos: list, folder: str, crossfades: list = None):
    """The ffmpeg command that joins the videos (not yet run), and the file it
    writes into `folder`. `crossfades` gives for each joint the seconds during
    which picture and sound of the two videos blend; 0 is a hard cut. The
    command reports its progress on stdout (-progress)."""
    common = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-nostdin",
              "-progress", "pipe:1"]
    parts = _parts(videos)
    paths = [path for path, _, _ in parts]
    crossfades = list(crossfades or []) + [0] * (len(parts) - 1 - len(crossfades or []))
    if not any(start or end for _, start, end in parts) and not any(crossfades) and can_copy(paths):
        out_path = os.path.join(folder, "joined.mp4")
        listing = os.path.join(folder, "joined.txt")
        with open(listing, "w", encoding="utf-8") as file:
            for path in paths:
                escaped = os.path.abspath(path).replace("'", "'\\''")
                file.write(f"file '{escaped}'\n")
        _, video, audio = _streams(paths[0])
        return common + [
            # not every ffmpeg version passes the rotation of phone videos on by itself
            "-display_rotation", str(rotation(video)),
            "-f", "concat", "-safe", "0", "-i", listing,
            "-map", "0:v:0", *(["-map", "0:a:0"] if audio else []),
            "-c", "copy", "-movflags", "+faststart", out_path], out_path

    out_path = os.path.join(folder, "joined.mkv")
    width, height = video_size(paths[0])  # as shown, i.e. turned upright
    fps = frame_rate(_streams(paths[0])[1])
    inputs, chain = [], []
    for i, (path, start, end) in enumerate(parts):
        info, _, audio = _streams(path)
        seconds = float(info["format"]["duration"]) - start - end
        if start or end:  # seeking exactly, as the video is converted
            inputs += ["-ss", f"{start:.3f}", "-t", f"{seconds:.3f}"]
        inputs += ["-i", path]
        # picture and sound exactly as long as the video, so that they stay together
        chain.append(
            f"[{i}:v:0]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,setpts=PTS-STARTPTS,fps={fps},"
            f"format=yuv420p,tpad=stop_mode=clone:stop_duration=1,trim=duration={seconds:.3f}[v{i}]")
        if audio:
            chain.append(f"[{i}:a:0]aresample={SAMPLE_RATE},"
                         f"aformat=sample_fmts=fltp:channel_layouts=stereo,apad,"
                         f"atrim=duration={seconds:.3f},asetpts=PTS-STARTPTS[a{i}]")
        else:  # silence for as long as the picture lasts
            chain.append(f"anullsrc=r={SAMPLE_RATE}:cl=stereo,atrim=duration={seconds:.3f},"
                         f"aformat=sample_fmts=fltp[a{i}]")
        if i == 0:
            video_so_far, audio_so_far, length = "[v0]", "[a0]", seconds
            continue
        fade = crossfades[i - 1]
        if fade:
            chain.append(f"{video_so_far}[v{i}]xfade=transition=fade:duration={fade:.3f}:"
                         f"offset={length - fade:.3f}[vj{i}]")
            chain.append(f"{audio_so_far}[a{i}]acrossfade=duration={fade:.3f}[aj{i}]")
        else:
            chain.append(f"{video_so_far}{audio_so_far}[v{i}][a{i}]concat=n=2:v=1:a=1[vj{i}][aj{i}]")
        video_so_far, audio_so_far, length = f"[vj{i}]", f"[aj{i}]", length + seconds - fade
    # nearly lossless, as the video is encoded once more when it is saved
    return common + inputs + [
        "-filter_complex", ";".join(chain), "-map", video_so_far, "-map", audio_so_far,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "14",
        "-c:a", "pcm_s16le", out_path], out_path


def join(videos: list, folder: str, crossfades: list = None) -> str:
    """Join the videos into a file in `folder`, and return its path."""
    command, out_path = join_command(videos, folder, crossfades)
    result = subprocess.run(command, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode("utf-8", "replace")[-2000:])
    return out_path
