"""Burn subtitles into a video with ffmpeg."""
import os

import ffmpeg

from .ass import write_ass
from .utils import LEGACY_ALIGNMENT

# Supported video encoders and their default CRF (visually near-lossless)
VIDEO_CODECS = {"libx264": 18, "libx265": 20}
PRESETS = ["ultrafast", "superfast", "veryfast", "faster", "fast",
           "medium", "slow", "slower", "veryslow"]
# Audio codecs that can be copied into an .mp4 without re-encoding
MP4_AUDIO_CODECS = {"aac", "mp3", "ac3", "eac3", "alac", "opus", "flac"}


def burn_in(path: str, srt_path: str, cues: list, out_path: str, style: dict,
            animation: str = "none", video_codec: str = "libx264", crf: int = None,
            preset: str = "medium"):
    """Write a copy of the video at `path` with the subtitles drawn into it."""
    video = ffmpeg.input(path)

    if animation == "none":
        subtitled = video.filter('subtitles', srt_path, force_style=force_style(style))
    else:
        # animations need per-word styling, which only the ASS format offers
        ass_path = os.path.splitext(srt_path)[0] + ".ass"
        width, height = video_size(path)
        with open(ass_path, "w", encoding="utf-8") as ass:
            write_ass(cues, ass, style, width, height, animation)
        subtitled = video.filter('subtitles', ass_path)

    output_args = {
        "vcodec": video_codec, "preset": preset,
        "crf": VIDEO_CODECS[video_codec] if crf is None else crf,
        # put the index at the start so the video can play while downloading
        "movflags": "+faststart",
    }
    if video_codec == "libx265":
        output_args["tag:v"] = "hvc1"  # needed for H.265 playback on Apple devices

    streams = [subtitled]
    audio_codecs = [s["codec_name"] for s in ffmpeg.probe(path)["streams"]
                    if s["codec_type"] == "audio"]
    if audio_codecs:
        streams.append(video.audio)
        if all(codec in MP4_AUDIO_CODECS for codec in audio_codecs):
            output_args["acodec"] = "copy"
        else:
            # e.g. PCM or Vorbis audio can't go into an .mp4 as-is
            output_args.update(acodec="aac", audio_bitrate="192k")

    ffmpeg.output(*streams, out_path, **output_args).run(
        quiet=True, overwrite_output=True)


def force_style(style: dict) -> str:
    return ",".join([
        f"FontName={style['font']}",
        f"FontSize={style['font_size']}",
        f"PrimaryColour={style['font_colour']}",
        # with BorderStyle=3 libass fills the box behind the text with OutlineColour
        f"OutlineColour={style['background_colour']}",
        "BorderStyle=3",
        "Outline=1",
        "Shadow=0",
        f"Alignment={LEGACY_ALIGNMENT[style['alignment']]}",
    ])


def video_size(path: str):
    """Displayed width and height of a video, taking rotation metadata into account."""
    stream = next(s for s in ffmpeg.probe(path)["streams"] if s["codec_type"] == "video")
    width, height = int(stream["width"]), int(stream["height"])
    rotation = stream.get("tags", {}).get("rotate") or next(
        (d.get("rotation") for d in stream.get("side_data_list", []) if "rotation" in d), 0)
    if abs(int(float(rotation))) % 180 == 90:
        width, height = height, width
    return width, height
