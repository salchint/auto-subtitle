import os
import argparse
import warnings
import tempfile
from .utils import filename, str2bool, write_srt, split_segments, hex2ass, LANGUAGES, POSITIONS
from .join import join
from .burn import burn_in, duration, DEFAULT_FONT, VIDEO_CODECS, PRESETS
from .corrections import load_replacements, apply_replacements
from .transcribe import MODELS, extract_audio, load_model, model_for_task, transcribe


TITLE_POSITIONS = {"top": 15, "middle": 50, "center": 50, "bottom": 85}


def title_position(value: str) -> float:
    if value.lower() in TITLE_POSITIONS:
        return TITLE_POSITIONS[value.lower()]
    try:
        position = float(value.rstrip("%"))
    except ValueError:
        position = -1
    if not 0 <= position <= 100:
        raise argparse.ArgumentTypeError(
            f"expected 'top', 'middle', 'bottom' or a percentage from 0 to 100, got {value}")
    return position


def title_options(args: dict, style: dict):
    """The title as write_ass expects it, or None; removes its options from args."""
    options = {key.removeprefix("title_"): args.pop(key) for key in list(args) if key.startswith("title")}
    text = options.pop("title")
    if text is None:
        return None
    edge = options["edge"]
    opaque_background = style["background_colour"][:2] + "00" + style["background_colour"][4:]
    return {
        "text": text.replace("\\n", "\n"), "duration": options["duration"],
        "font": options["font"] or style["font"], "size": options["size"],
        "colour": options["colour"] or style["font_colour"], "position": options["position"],
        "edge": edge,
        "edge_colour": options["shadow_colour"] if edge == "shadow"
        else options["outline_colour"] or opaque_background,
        "edge_width": options["shadow_distance"] if edge == "shadow" else options["outline_width"],
    }


def main():
    parser = argparse.ArgumentParser(
        prog="auto_subtitle",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("video", nargs="+", type=str,
                        help="paths to video files to transcribe")
    parser.add_argument("--join", type=str2bool, default=False,
                        help="join the videos one after the other into a single video, named "
                             "after the first; videos that differ in size, frame rate or sound "
                             "are converted to match the first one")
    parser.add_argument("--model", default="turbo",
                        choices=MODELS, help="name of the Whisper model to use")
    parser.add_argument("--output_dir", "-o", type=str,
                        default=".", help="directory to save the outputs")
    parser.add_argument("--output_srt", type=str2bool, default=False,
                        help="whether to output the .srt file along with the video files")
    parser.add_argument("--srt_only", type=str2bool, default=False,
                        help="only generate the .srt file and not create overlayed video")
    parser.add_argument("--verbose", type=str2bool, default=False,
                        help="whether to print out the progress and debug messages")

    parser.add_argument("--task", type=str, default="transcribe", choices=[
                        "transcribe", "translate"], help="whether to perform X->X speech recognition ('transcribe') or X->English translation ('translate')")
    parser.add_argument("--language", type=str, default="auto", choices=["auto", *LANGUAGES],
    help="What is the origin language of the video? If unset, it is detected automatically.")

    accuracy = parser.add_argument_group("transcription accuracy")
    accuracy.add_argument("--initial_prompt", type=str, default=None,
                          help="text that hints Whisper at names, terms and spelling, "
                               "e.g. \"Outbreak Costa Rica. Surf, Tamarindo, pura vida.\"")
    accuracy.add_argument("--carry_initial_prompt", type=str2bool, default=True,
                          help="keep applying --initial_prompt throughout the video, not just at the start")
    accuracy.add_argument("--replacements", type=str, default=None,
                          help="file of corrections applied before burning in, one 'wrong = right' per line")

    style = parser.add_argument_group("subtitle style")
    style.add_argument("--font", type=str, default=DEFAULT_FONT,
                       help="name of an installed font to render the subtitles with "
                            "(Patrick Hand comes with this program)")
    style.add_argument("--font_size", type=int, default=18,
                       help="font size (relative to a 288px-high canvas, scaled to the video)")
    style.add_argument("--font_colour", "--font_color", type=hex2ass, default="#1B2A4A",
                       help="text colour as #RRGGBB or #RRGGBBAA (AA = opacity); default is dark navy blue")
    style.add_argument("--background_colour", "--background_color", type=hex2ass, default="#F2C14ECC",
                       help="colour of the box behind the text as #RRGGBB or #RRGGBBAA; default is warm gold at 80%% opacity")
    style.add_argument("--position", type=str, default="bottom", choices=list(POSITIONS),
                       help="where on the screen to place the subtitles")
    style.add_argument("--max_lines", type=int, default=1,
                       help="maximum number of lines shown at once")
    style.add_argument("--max_line_width", type=int, default=42,
                       help="maximum characters per line; 0 keeps Whisper's original (often long) segments")
    style.add_argument("--animation", type=str, default="none", choices=["none", "karaoke", "pop"],
                       help="word-by-word animation: 'karaoke' colours the word being spoken, "
                            "'pop' makes each word pop in as it is spoken")
    style.add_argument("--highlight_colour", "--highlight_color", type=hex2ass, default="#A4161A",
                       help="colour of the spoken word with --animation karaoke; default is deep crimson")

    title = parser.add_argument_group(
        "title", "a title shown at the start of the video; it fades out at the end")
    title.add_argument("--title", type=str, default=None, nargs="?", const="",
                       help="text of the title, \\n starts a new line; without text, the file name "
                            "without extension is used; without this option, there is no title")
    title.add_argument("--title_duration", type=float, default=2.5,
                       help="seconds the title is shown")
    title.add_argument("--title_font", type=str, default=None,
                       help="font of the title; if not given, the subtitles' --font")
    title.add_argument("--title_size", type=float, default=32,
                       help="font size of the title, measured like --font_size")
    title.add_argument("--title_colour", "--title_color", type=hex2ass, default=None,
                       help="text colour of the title; if not given, the subtitles' --font_colour")
    title.add_argument("--title_position", type=title_position, default="middle",
                       help="'top', 'middle', 'bottom' or a percentage of the height (0 = top) "
                            "for the title's centre; it is always centred horizontally")
    title.add_argument("--title_edge", type=str, default="outline", choices=["none", "outline", "shadow"],
                       help="an outline around the letters or a soft shadow")
    title.add_argument("--title_outline_colour", "--title_outline_color", type=hex2ass, default=None,
                       help="colour of the outline; if not given, the subtitles' --background_colour, opaque")
    title.add_argument("--title_outline_width", type=float, default=2,
                       help="width of the outline, measured like --font_size")
    title.add_argument("--title_shadow_colour", "--title_shadow_color", type=hex2ass, default="#000000",
                       help="colour of the shadow, which is drawn 80%% opaque and slightly blurred")
    title.add_argument("--title_shadow_distance", type=float, default=2,
                       help="distance of the shadow, measured like --font_size")

    picture = parser.add_argument_group("picture")
    picture.add_argument("--smooth_skin", type=str, default=None, choices=["gentle", "medium", "strong"],
                         help="soften skin and fine wrinkles, keeping edges, hair and background sharp; "
                              "if not given, the picture is unchanged")

    ending = parser.add_argument_group("start and end of the video")
    ending.add_argument("--cut_start", type=float, default=0, metavar="SECONDS",
                        help="leave out this many seconds at the start of the video")
    ending.add_argument("--cut_end", type=float, default=0, metavar="SECONDS",
                        help="leave out this many seconds at the end of the video")
    ending.add_argument("--fade_out", type=float, default=0, metavar="SECONDS",
                        help="fade picture and sound out to black and silence during this many "
                             "seconds at the end; 0 = no fade")

    sound = parser.add_argument_group("sound", "changing the sound re-encodes it as AAC")
    sound.add_argument("--loudness", type=float, default=None, metavar="LUFS",
                       help="even out the volume to this loudness, e.g. -16, which is usual for "
                            "speech on phones; peaks are kept below -1.5 dBTP; "
                            "if not given, the volume is unchanged")
    sound.add_argument("--reduce_noise", type=str2bool, default=False,
                       help="reduce steady background noise such as wind, hum or traffic")

    encoding = parser.add_argument_group(
        "video encoding", "burning in subtitles re-encodes the video; audio is copied unchanged when possible")
    encoding.add_argument("--video_codec", type=str, default="libx264", choices=list(VIDEO_CODECS),
                          help="H.264 (libx264) plays everywhere; H.265 (libx265) gives smaller files")
    encoding.add_argument("--crf", type=int, default=None,
                          help="quality, 0-51, lower is better and bigger; default 18 for libx264 "
                               "and 20 for libx265 (both visually near-lossless)")
    encoding.add_argument("--preset", type=str, default="medium", choices=PRESETS,
                          help="encoding speed; slower presets give smaller files at the same quality")

    args = parser.parse_args().__dict__
    model_name: str = args.pop("model")
    output_dir: str = args.pop("output_dir")
    output_srt: bool = args.pop("output_srt")
    srt_only: bool = args.pop("srt_only")
    language: str = args.pop("language")
    replacements_path: str = args.pop("replacements")
    try:
        replacements = load_replacements(replacements_path) if replacements_path else []
    except (OSError, ValueError) as error:
        parser.error(f"--replacements: {error}")
    style = {key: args.pop(key) for key in (
        "font", "font_size", "font_colour", "background_colour", "highlight_colour")}
    style["alignment"] = POSITIONS[args.pop("position")]
    title = title_options(args, style)
    loudness: float = args.pop("loudness")
    reduce_noise: bool = args.pop("reduce_noise")
    skin: str = args.pop("smooth_skin")
    cut: float = args.pop("cut_end")
    cut_start: float = args.pop("cut_start")
    fade: float = args.pop("fade_out")
    if cut < 0 or cut_start < 0 or fade < 0:
        parser.error("--cut_start, --cut_end and --fade_out must not be negative")
    if loudness is not None and not -70 <= loudness <= -5:
        parser.error("--loudness must be between -70 and -5")
    animation: str = args.pop("animation")
    max_lines: int = args.pop("max_lines")
    max_line_width: int = args.pop("max_line_width")
    if max_lines < 1 or max_line_width < 0:
        parser.error("--max_lines must be >= 1 and --max_line_width must be >= 0")
    video_codec: str = args.pop("video_codec")
    crf: int = args.pop("crf")
    preset: str = args.pop("preset")
    if crf is not None and not 0 <= crf <= 51:
        parser.error("--crf must be between 0 and 51")
    split = bool(max_line_width) or animation != "none"
    # per-word timings let us split long segments into short, correctly timed
    # cues and animate individual words
    args["word_timestamps"] = split

    os.makedirs(output_dir, exist_ok=True)

    model_name = model_for_task(model_name, args["task"])

    if model_name.endswith(".en"):
        warnings.warn(
            f"{model_name} is an English-only model, forcing English detection.")
        args["language"] = "en"
    # if translate task used and language argument is set, then use it
    elif language != "auto":
        args["language"] = language

    videos = args.pop("video")
    joined = args.pop("join") and len(videos) > 1
    model = load_model(model_name)

    work = tempfile.TemporaryDirectory(prefix="auto_subtitle_")
    if joined:
        print(f"Joining {len(videos)} videos...")
        jobs = [(join(videos, work.name), filename(videos[0]))]
    else:
        jobs = [(path, filename(path)) for path in videos]

    for path, name in jobs:
        print(f"Generating subtitles for {name}... This might take a while.")
        segments = transcribe(model, extract_audio(path), **args)
        cues = apply_replacements(segments, replacements)
        if split:
            cues = split_segments(cues, max_lines, max_line_width)

        srt_dir = output_dir if output_srt or srt_only else tempfile.gettempdir()
        srt_path = os.path.join(srt_dir, f"{name}.srt")
        with open(srt_path, "w", encoding="utf-8") as srt:
            write_srt(cues, file=srt)
        if srt_only:
            continue

        if (cut or cut_start) and duration(path) - cut - cut_start < 0.5:
            print(f"Skipping {name}: it is not longer than --cut_start and --cut_end.")
            continue
        print(f"Adding subtitles to {name}...")
        out_path = os.path.join(output_dir, f"{name}.mp4")
        burn_in(path, srt_path, cues, out_path, style, animation, video_codec, crf, preset,
                {**title, "text": name} if title and not title["text"] else title,
                loudness, reduce_noise, skin, cut, fade or None, cut_start)
        print(f"Saved subtitled video to {os.path.abspath(out_path)}.")


if __name__ == '__main__':
    main()
