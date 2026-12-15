"""Burn subtitles into a video with ffmpeg."""
import os

import ffmpeg

from .ass import write_ass
from .enhance import LOUDNESS, audio_filters
from .utils import LEGACY_ALIGNMENT

# Supported video encoders and their default CRF (visually near-lossless)
VIDEO_CODECS = {"libx264": 18, "libx265": 20}
PRESETS = ["ultrafast", "superfast", "veryfast", "faster", "fast",
           "medium", "slow", "slower", "veryslow"]
# Audio codecs that can be copied into an .mp4 without re-encoding
MP4_AUDIO_CODECS = {"aac", "mp3", "ac3", "eac3", "alac", "opus", "flac"}
# Fonts that come with this program and can be used without installing them
FONTS = os.path.join(os.path.dirname(__file__), "fonts")
DEFAULT_FONT = "Patrick Hand"


def burn_in(path: str, srt_path: str, cues: list, out_path: str, style: dict,
            animation: str = "none", video_codec: str = "libx264", crf: int = None,
            preset: str = "medium", title: dict = None, loudness: float = None,
            denoise: bool = False):
    """Write a copy of the video at `path` with the subtitles drawn into it."""
    if animation == "none" and not title:
        subtitles, options = srt_path, {"force_style": force_style(style)}
    else:
        # animations and the title need styling that only the ASS format offers
        subtitles, options = os.path.splitext(srt_path)[0] + ".ass", {}
        save_ass(path, cues, subtitles, style, animation, title)
    filters = audio_filters(path, denoise, loudness is not None, loudness or LOUDNESS)
    encode(path, subtitles, out_path, video_codec, crf, preset, filters, **options).run(
        quiet=True, overwrite_output=True)


def save_ass(path: str, cues: list, ass_path: str, style: dict, animation: str,
             title: dict = None):
    """Write the cues, and the title if any, as an ASS file that fits the video at `path`."""
    width, height = video_size(path)
    if title:  # not longer than the video
        title = {**title, "duration": min(title["duration"], duration(path))}
    with open(ass_path, "w", encoding="utf-8") as ass:
        write_ass(cues, ass, style, width, height, animation, title)


def duration(path: str) -> float:
    return float(ffmpeg.probe(path)["format"]["duration"])


def encode(path: str, subtitles: str, out_path: str, video_codec: str = "libx264",
           crf: int = None, preset: str = "medium", audio_filters: list = None, **options):
    """The ffmpeg command that draws a subtitle file into a video (not yet run)."""
    video = ffmpeg.input(path)
    output_args = {
        "vcodec": video_codec, "preset": preset,
        "crf": VIDEO_CODECS[video_codec] if crf is None else crf,
        # put the index at the start so the video can play while downloading
        "movflags": "+faststart",
    }
    if video_codec == "libx265":
        output_args["tag:v"] = "hvc1"  # needed for H.265 playback on Apple devices

    streams = [video.filter("subtitles", subtitles, fontsdir=FONTS, **options)]
    audio_codecs = [s["codec_name"] for s in ffmpeg.probe(path)["streams"]
                    if s["codec_type"] == "audio"]
    if audio_codecs:
        audio = video.audio
        for name, arguments in audio_filters or []:
            audio = audio.filter(name, **arguments)
        streams.append(audio)
        if audio_filters:  # changed sound has to be encoded again
            output_args.update(acodec="aac", audio_bitrate="192k")
        elif all(codec in MP4_AUDIO_CODECS for codec in audio_codecs):
            output_args["acodec"] = "copy"
        else:
            # e.g. PCM or Vorbis audio can't go into an .mp4 as-is
            output_args.update(acodec="aac", audio_bitrate="192k")

    return ffmpeg.output(*streams, out_path, **output_args)


def preview(path: str, time: float, subtitles: str = None, height: int = 720):
    """The ffmpeg command that prints one frame as PNG (not yet run)."""
    frame = ffmpeg.input(path, ss=time)
    if subtitles:
        # seeking restarts the clock at 0, but the subtitles need the real time
        frame = (frame.filter("setpts", f"PTS-STARTPTS+{time:.3f}/TB")
                 .filter("subtitles", subtitles, fontsdir=FONTS).filter("setpts", "PTS-STARTPTS"))
    return frame.filter("scale", -2, height).output(
        "pipe:", format="image2pipe", vcodec="png", vframes=1)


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

