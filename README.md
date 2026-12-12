# Automatic subtitles in your videos

This repository uses `ffmpeg` and [OpenAI's Whisper](https://openai.com/blog/whisper) to automatically generate and overlay subtitles on any video.

## Installation

To get started, you'll need Python 3.10 or newer. Install it from a copy of this repository into a virtual environment (on Debian and Ubuntu, the system Python refuses `pip install` outside one):

```bash
cd auto_subtitle                 # the folder containing setup.py
python3 -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install .                    # or `pip install -e .` to work on the code
```

This installs Whisper and PyTorch, which is a large download (several GB with GPU support). Whisper uses an NVIDIA GPU automatically if one is available, and downloads each model to `~/.cache/whisper` the first time it is used. Activate the virtual environment again (`source .venv/bin/activate`) in each new terminal before running `auto_subtitle`.

### Without an NVIDIA graphics card

`auto_subtitle` also runs on the CPU, only slower; no settings need to be changed. On Linux, the normal installation downloads large NVIDIA libraries that are useless on such a computer. To avoid that, install the CPU-only version of PyTorch first, inside the activated virtual environment (about 2 GB on disk instead of 5-6 GB):

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install .
```

If transcription is too slow or the computer runs out of memory, use a smaller model (`--model base` or `--model tiny`). `--preset veryfast` speeds up burning in the subtitles.

### ffmpeg and font

You'll also need to install [`ffmpeg`](https://ffmpeg.org/), which is available from most package managers:

```bash
# on Ubuntu or Debian
sudo apt update && sudo apt install ffmpeg

# on MacOS using Homebrew (https://brew.sh/)
brew install ffmpeg

# on Windows using Chocolatey (https://chocolatey.org/)
choco install ffmpeg
```

Burning in subtitles needs an `ffmpeg` built with `libass`. Check that this prints a `subtitles` line:

    ffmpeg -hide_banner -filters | grep subtitles

The default subtitle font is Aerolite. Install it on your system, or choose another installed font with `--font`; if the font isn't found, a fallback font is used without warning.

## Usage

The following command will generate a `subtitled/video.mp4` file contained the input video with overlayed subtitles.

    auto_subtitle /path/to/video.mp4 -o subtitled/

The default setting (which selects the `small` model) works well for transcribing English. You can optionally use a bigger model for better results (especially with other languages). The available models are `tiny`, `tiny.en`, `base`, `base.en`, `small`, `small.en`, `medium`, `medium.en`, `large`.

    auto_subtitle /path/to/video.mp4 --model medium

Adding `--task translate` will translate the subtitles into English:

    auto_subtitle /path/to/video.mp4 --task translate

### Improving accuracy

Smaller models often misspell names and special terms. Two options help:

- `--initial_prompt` – a short text that hints Whisper at the names, terms and spelling to expect. By default it applies throughout the video (`--carry_initial_prompt true`); keep it short and natural, as Whisper may otherwise echo it during silence.

      auto_subtitle video.mp4 --initial_prompt "Outbreak Costa Rica. Surf, Tamarindo, Nosara, pura vida."

- `--replacements` – a file of corrections applied before the subtitles are burned in, one `wrong = right` rule per line. Matching ignores case and punctuation and only matches whole words; an empty right side removes the words (e.g. fillers). Corrected words keep their timing, so this works with animations too.

      # fixes.txt
      costa rika = Costa Rica
      Costarica  = Costa Rica
      um =

      auto_subtitle video.mp4 --replacements fixes.txt

### Subtitle style

By default, subtitles are rendered in the `Aerolite` font in dark navy blue (`#1B2A4A`) on a slightly transparent warm gold box (`#F2C14ECC`, 80% opacity) at the bottom of the video. You can change this with:

- `--font` – name of any installed font (e.g. `"DejaVu Sans"`)
- `--font_size` – font size, relative to a 288px-high canvas and scaled to the video (default `18`)
- `--font_colour` / `--font_color` – text colour as `#RRGGBB`, or `#RRGGBBAA` where `AA` is the opacity
- `--background_colour` / `--background_color` – colour of the box behind the text, same format
- `--position` – one of `bottom`, `top`, `center`, `left`, `right`, `bottom-left`, `bottom-right`, `top-left`, `top-right`
- `--max_lines` – maximum number of lines shown at once (default `1`)
- `--max_line_width` – maximum characters per line (default `42`). Longer passages are split into several short subtitles, timed using Whisper's word timestamps. `0` keeps Whisper's original segments.
- `--animation` – word-by-word animation (default `none`):
  - `karaoke` – the whole line is visible and the word being spoken is coloured in the highlight colour
  - `pop` – each word pops in (grows, overshoots slightly and settles) at the moment it is spoken
- `--highlight_colour` / `--highlight_color` – colour of the spoken word with `--animation karaoke` (default deep crimson `#A4161A`)

Animated subtitles are rendered from an `.ass` file (saved next to the `.srt` when `--output_srt true` is used).

For example, white text on a semi-transparent black box at the top:

    auto_subtitle /path/to/video.mp4 --font "DejaVu Sans" --font_color "#FFFFFF" --background_color "#000000AA" --position top

### Video quality

Burning in subtitles means the video has to be re-encoded. The audio is copied unchanged (it is only converted to AAC if its format can't be stored in an `.mp4`, e.g. PCM).

- `--video_codec` – `libx264` (H.264, plays everywhere; default) or `libx265` (H.265, smaller files)
- `--crf` – quality from 0 to 51, lower is better (and bigger). Defaults to a visually near-lossless 18 for H.264 and 20 for H.265.
- `--preset` – encoding speed from `ultrafast` to `veryslow` (default `medium`); slower presets give smaller files at the same quality

Run the following to view all available options:

    auto_subtitle --help

## License

This script is open-source and licensed under the MIT License. For more details, check the [LICENSE](LICENSE) file.
