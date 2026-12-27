# Automatic subtitles in your videos

Recognises the speech in a video and burns it into the picture as subtitles, with a choice of fonts, colours and word-by-word animations. It can be used on the command line or through a simple window.

Speech recognition runs on your own computer, using [faster-whisper](https://github.com/SYSTRAN/faster-whisper): a fast reimplementation of the Whisper speech recognition models that OpenAI published, built on [CTranslate2](https://github.com/OpenNMT/CTranslate2). It doesn't need PyTorch, an OpenAI account or an internet connection (except to download a model once), and works well without a graphics card. Subtitles are drawn into the video with [`ffmpeg`](https://ffmpeg.org/).

## Installation

To get started, you'll need Python 3.10 or newer. Install it from a copy of this repository into a virtual environment (on Debian and Ubuntu, the system Python refuses `pip install` outside one):

```bash
cd auto_subtitle                 # the folder containing setup.py
python3 -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install .                    # or `pip install -e .` to work on the code
```

This needs about 400 MB of disk space. Each speech model is downloaded from Hugging Face (converted to the CTranslate2 format) to `~/.cache/huggingface` the first time it is used; after that, no internet connection is needed. Activate the virtual environment again (`source .venv/bin/activate`) in each new terminal before running `auto_subtitle`.

### With an NVIDIA graphics card (optional)

Without further steps, speech recognition runs on the CPU. To use an NVIDIA graphics card on Linux, install the `gpu` extra instead, which adds about 1 GB:

```bash
pip install ".[gpu]"
```

The graphics card is then used automatically. If it can't be used, `auto_subtitle` says so and continues on the CPU.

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

The default subtitle font is [Patrick Hand](https://fonts.google.com/specimen/Patrick+Hand) by Patrick Wagesreiter, which comes with this program (SIL Open Font License, see `auto_subtitle/fonts`). Choose another installed font with `--font`; if the font isn't found, a fallback font is used without warning.

## Graphical interface

If you prefer a window to the command line, install the `gui` extra and start `auto_subtitle_gui`:

```bash
pip install ".[gui]"             # or ".[gpu,gui]" with an NVIDIA graphics card
sudo apt install libxcb-cursor0  # on Ubuntu and its variants
auto_subtitle_gui
```

It leads through five steps: choose a video, check and correct the text, pick a look, add a title, and enhance picture and sound. Several videos can be chosen in the first step; they are joined one after the other. Each can be shortened at its start and end, for example where a hand reaches for the phone, and can cross-fade into the next for up to 2 seconds. The preview shows exactly how the subtitles will appear in your video. The interface is available in English and German; it follows the language of the system and can be switched at the top right.

### Installation package for Ubuntu

For people who don't want to use the command line, `packaging/build-deb.sh` builds a `.deb` file for Ubuntu 24.04 and later (including Lubuntu) on amd64. It brings its own Python and Python packages; the system only has to provide ffmpeg and a few libraries, which are installed along with it. After a double-click on the file and installing it, "Auto Subtitle" is in the menu. It runs on the CPU; the speech recognition is downloaded when it is first used.

```bash
packaging/build-deb.sh     # needs uv and dpkg-deb; writes dist/auto-subtitle_<version>_amd64.deb
```

## Usage on the command line

The following command writes `subtitled/video.mp4`, a copy of the video with the subtitles drawn in.

    auto_subtitle /path/to/video.mp4 -o subtitled/

The default model, `turbo`, is nearly as accurate as `large` but much faster, and needs about 2 GB of memory. If the computer is too slow or runs out of memory, choose a smaller model, which makes more mistakes. The available models are `tiny`, `base`, `small`, `medium`, `large` (`large-v3`; also `large-v1` and `large-v2`) and `turbo` (`large-v3-turbo`); the `.en` variants of the four smallest only understand English. Without a graphics card, `small` is about three times faster than `turbo`.

    auto_subtitle /path/to/video.mp4 --model small

With several videos, each gets its own subtitled copy. `--join True` joins them one after the other into a single video named after the first. Clips that match in size, frame rate and sound, as clips from the same phone usually do, are joined in a moment without changing them; others are converted to the size, frame rate and sound of the first, with black bars where the shape differs.

    auto_subtitle clip1.mp4 clip2.mp4 clip3.mp4 --join True -o subtitled/

Adding `--task translate` will translate the subtitles into English. `turbo` can't translate, so `medium` is used instead unless you choose another model:

    auto_subtitle /path/to/video.mp4 --task translate

### Improving accuracy

Smaller models often misspell names and special terms. Two options help:

- `--initial_prompt` – a short text that hints the speech recognition at the names, terms and spelling to expect. By default it applies throughout the video (`--carry_initial_prompt true`); keep it short and natural, as it may otherwise turn up in the subtitles during silence.

      auto_subtitle video.mp4 --initial_prompt "Outbreak Costa Rica. Surf, Tamarindo, Nosara, pura vida."

- `--replacements` – a file of corrections applied before the subtitles are burned in, one `wrong = right` rule per line. Matching ignores case and punctuation and only matches whole words; an empty right side removes the words (e.g. fillers). Corrected words keep their timing, so this works with animations too.

      # fixes.txt
      costa rika = Costa Rica
      Costarica  = Costa Rica
      um =

      auto_subtitle video.mp4 --replacements fixes.txt

### Subtitle style

By default, subtitles are rendered in the `Patrick Hand` font in dark navy blue (`#1B2A4A`) on a slightly transparent warm gold box (`#F2C14ECC`, 80% opacity) at the bottom of the video. You can change this with:

- `--font` – name of any installed font (e.g. `"DejaVu Sans"`)
- `--font_size` – font size, relative to a 288px-high canvas and scaled to the video (default `18`)
- `--font_colour` / `--font_color` – text colour as `#RRGGBB`, or `#RRGGBBAA` where `AA` is the opacity
- `--background_colour` / `--background_color` – colour of the box behind the text, same format
- `--position` – one of `bottom`, `top`, `center`, `left`, `right`, `bottom-left`, `bottom-right`, `top-left`, `top-right`
- `--max_lines` – maximum number of lines shown at once (default `1`)
- `--max_line_width` – maximum characters per line (default `42`). Longer passages are split into several short subtitles, timed by the moment each word is spoken. `0` keeps the speech recognition's original, often long segments.
- `--animation` – word-by-word animation (default `none`):
  - `karaoke` – the whole line is visible and the word being spoken is coloured in the highlight colour
  - `pop` – each word pops in (grows, overshoots slightly and settles) at the moment it is spoken
- `--highlight_colour` / `--highlight_color` – colour of the spoken word with `--animation karaoke` (default deep crimson `#A4161A`)

Animated subtitles are rendered from an `.ass` file (saved next to the `.srt` when `--output_srt true` is used).

For example, white text on a semi-transparent black box at the top:

    auto_subtitle /path/to/video.mp4 --font "DejaVu Sans" --font_color "#FFFFFF" --background_color "#000000AA" --position top

### Title

`--title` shows a title in the first 2.5 seconds; it fades out at the end. Without text, the file name without extension is used. The title is always centred horizontally and, unless set otherwise, uses the subtitles' font and text colour with an outline in their background colour.

    auto_subtitle video.mp4 --title "Mit dem Baum sein" --title_position top --title_edge shadow

- `--title_duration` – seconds the title is shown (default `2.5`; never longer than the video)
- `--title_font`, `--title_size` (default `32`, measured like `--font_size`), `--title_colour`
- `--title_position` – `top`, `middle` (default), `bottom`, or a percentage of the height for the title's centre (`0` = top)
- `--title_edge` – `outline` (default), `shadow` or `none`
- `--title_outline_colour`, `--title_outline_width` (default `2`)
- `--title_shadow_colour` (default black), `--title_shadow_distance` (default `2`); the shadow is slightly blurred and 80% opaque

In the window, step 4 offers the same choices. The title's font, size and colours start either from the subtitle look or from the last used title style, which can be chosen at the bottom of that step.

### Picture

`--smooth_skin gentle` (or `medium`, `strong`) softens skin and fine wrinkles. An edge-preserving blur (ffmpeg's `bilateral`) is blended in only where the colour is skin-like, so hair, eyes and the background stay sharp; other skin-coloured surfaces such as wood or sand become slightly softer too. Saving takes about two to three times as long.

### Start and end of the video

`--cut_start SECONDS` leaves out the first seconds, for example where a hand starts the recording; the subtitles and the title move along. `--cut_end SECONDS` leaves out the last seconds, for example where a hand reaches for the phone. `--fade_out SECONDS` fades picture, subtitles and sound out to black and silence at the (new) end. Fading re-encodes the sound as AAC.

### Sound

Both options re-encode the sound as AAC (192 kbit/s); without them, it is copied unchanged.

- `--loudness` – evens out the volume to this loudness, e.g. `-16` LUFS, which is usual for speech on phones. The loudness is measured first; if the peaks allow, the volume is changed by one constant amount, otherwise ffmpeg's `loudnorm` adjusts it as it goes. Peaks are kept below −1.5 dBTP.
- `--reduce_noise true` – lowers steady background noise such as wind, hum or traffic (ffmpeg's `afftdn`).

      auto_subtitle video.mp4 --loudness -16 --reduce_noise true

In the window, step 5 offers these as switches, with a choice of strength for the skin smoothing and of seconds for cutting and fading, and plays 8.1 seconds of the sound as it will be saved.

### Video quality

Burning in subtitles means the video has to be re-encoded. The audio is copied unchanged (it is only converted to AAC if its format can't be stored in an `.mp4`, e.g. PCM).

- `--video_codec` – `libx264` (H.264, plays everywhere; default) or `libx265` (H.265, smaller files)
- `--crf` – quality from 0 to 51, lower is better (and bigger). Defaults to a visually near-lossless 18 for H.264 and 20 for H.265.
- `--preset` – encoding speed from `ultrafast` to `veryslow` (default `medium`); slower presets give smaller files at the same quality

Run the following to view all available options:

    auto_subtitle --help

## License

This script is open-source and licensed under the MIT License. For more details, check the [LICENSE](LICENSE) file.
