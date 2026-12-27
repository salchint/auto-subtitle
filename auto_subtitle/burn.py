"""Burn subtitles into a video with ffmpeg."""
import os

import ffmpeg

from .ass import write_ass
from .enhance import LOUDNESS, audio_filters, smooth_skin
from .utils import LEGACY_ALIGNMENT, shift_cues, write_srt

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
            denoise: bool = False, skin: str = None, cut: float = 0, fade: float = None,
            cut_start: float = 0):
    """Write a copy of the video at `path` with the subtitles drawn into it;
    `cut_start` seconds are left out at the start and `cut` seconds at the end,
    and the last `fade` seconds fade out."""
    end = duration(path) - cut if cut else None
    if (end or duration(path)) - cut_start < 0.5:
        raise ValueError("there is nothing left of the video after cutting it")
    if animation == "none" and not title:
        subtitles, options = srt_path, {"force_style": force_style(style)}
        if cut_start:  # the subtitles have to start earlier, too
            subtitles = os.path.splitext(srt_path)[0] + ".cut.srt"
            with open(subtitles, "w", encoding="utf-8") as srt:
                write_srt(shift_cues(cues, cut_start), srt)
    else:
        # animations and the title need styling that only the ASS format offers
        subtitles, options = os.path.splitext(srt_path)[0] + ".ass", {}
        save_ass(path, cues, subtitles, style, animation, title, end, cut_start)
    filters = audio_filters(path, denoise, loudness is not None, loudness or LOUDNESS, end, cut_start)
    encode(path, subtitles, out_path, video_codec, crf, preset, filters, skin, end, fade,
           start=cut_start, **options).run(quiet=True, overwrite_output=True)


def save_ass(path: str, cues: list, ass_path: str, style: dict, animation: str,
             title: dict = None, end: float = None, start: float = 0):
    """Write the cues, and the title if any, as an ASS file that fits the video at `path`.
    If the first `start` seconds are cut off, the times are moved accordingly."""
    width, height = video_size(path)
    if start:
        cues = shift_cues(cues, start)
    if title:  # not longer than the video
        title = {**title, "duration": min(title["duration"], (end or duration(path)) - start)}
    with open(ass_path, "w", encoding="utf-8") as ass:
        write_ass(cues, ass, style, width, height, animation, title)


def duration(path: str) -> float:
    return float(ffmpeg.probe(path)["format"]["duration"])


BLACK_AT_END = 0.4  # seconds of full black at the end of a fade-out


def encode(path: str, subtitles: str, out_path: str, video_codec: str = "libx264",
           crf: int = None, preset: str = "medium", audio_filters: list = None, skin: str = None,
           end: float = None, fade: float = None, start: float = 0, **options):
    """The ffmpeg command that draws a subtitle file into a video (not yet run).
    The video starts at `start` seconds (the subtitle times count from there),
    ends at `end` seconds, and fades out to black and silence during the last
    `fade` seconds."""
    # seeking the input re-encodes from exactly there, with the clock restarting at 0
    video = ffmpeg.input(path, ss=f"{start:.3f}") if start else ffmpeg.input(path)
    output_args = {
        "vcodec": video_codec, "preset": preset,
        "crf": VIDEO_CODECS[video_codec] if crf is None else crf,
        # put the index at the start so the video can play while downloading
        "movflags": "+faststart",
    }
    if video_codec == "libx265":
        output_args["tag:v"] = "hvc1"  # needed for H.265 playback on Apple devices

    if end:
        output_args["t"] = f"{end - start:.3f}"
    fade_start = max((end or duration(path)) - start - fade, 0) if fade else None

    picture = smooth_skin(video.video, skin) if skin else video.video
    picture = picture.filter("subtitles", subtitles, fontsdir=FONTS, **options)
    if fade:  # after the subtitles, so that they fade out too; fully black before the end
        picture = picture.filter("fade", type="out", start_time=f"{fade_start:.3f}",
                                 duration=f"{max(fade - BLACK_AT_END, fade / 2):.3f}")
    streams = [picture]
    audio_codecs = [s["codec_name"] for s in ffmpeg.probe(path)["streams"]
                    if s["codec_type"] == "audio"]
    if audio_codecs:
        audio = video.audio
        for name, arguments in audio_filters or []:
            audio = audio.filter(name, **arguments)
        if fade:
            audio = audio.filter("afade", type="out", start_time=f"{fade_start:.3f}", duration=fade)
        streams.append(audio)
        if audio_filters or fade:  # changed sound has to be encoded again
            output_args.update(acodec="aac", audio_bitrate="192k")
        elif all(codec in MP4_AUDIO_CODECS for codec in audio_codecs):
            output_args["acodec"] = "copy"
        else:
            # e.g. PCM or Vorbis audio can't go into an .mp4 as-is
            output_args.update(acodec="aac", audio_bitrate="192k")

    return ffmpeg.output(*streams, out_path, **output_args)


def preview(path: str, time: float, subtitles: str = None, height: int = 720, skin: str = None,
            start: float = 0):
    """The ffmpeg command that prints one frame as PNG (not yet run); the
    subtitle times count from `start`, where the saved video will begin."""
    frame = ffmpeg.input(path, ss=time).video
    if skin:
        frame = smooth_skin(frame, skin)
    if subtitles:
        # seeking restarts the clock at 0, but the subtitles need the real time
        frame = (frame.filter("setpts", f"PTS-STARTPTS+{time - start:.3f}/TB")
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

