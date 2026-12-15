"""Enhance the sound: even out the volume and reduce background noise.

Run as `python -m auto_subtitle.enhance VIDEO DENOISE NORMALISE` (0 or 1 each),
it prints the ffmpeg audio filters as JSON; the window does this in the
background, as measuring takes a moment.
"""
import json
import math
import re
import subprocess
import sys

import ffmpeg

# Loudness as usual for speech on phones, with room below 0 dBTP for the AAC
# encoder; noise reduction that also follows changing noise.
LOUDNESS = -16.0
TRUE_PEAK = -1.5
DENOISE = {"nr": 12, "tn": 1}


def audio_filters(path: str, denoise: bool, normalise: bool, loudness: float = LOUDNESS) -> list:
    """The audio filters as (name, arguments) for the chosen enhancements."""
    filters = [("afftdn", dict(DENOISE))] if denoise else []
    if not normalise:
        return filters
    measured = measure(path, filters)
    if not measured:  # silence
        return filters
    normalising = [
        # With the measured values, loudnorm changes the volume by one constant
        # amount if the peaks allow; allowing the measured loudness range keeps
        # it from compressing the dynamics for that reason alone.
        ("loudnorm", {"I": loudness, "TP": TRUE_PEAK,
                      "LRA": round(min(max(11, float(measured["input_lra"]) + 0.1), 50), 1),
                      "measured_I": measured["input_i"], "measured_TP": measured["input_tp"],
                      "measured_LRA": measured["input_lra"], "measured_thresh": measured["input_thresh"],
                      "offset": measured["target_offset"], "linear": "true"}),
        ("aresample", {"out_sample_rate": sample_rate(path)}),  # loudnorm works at 192 kHz
    ]
    if float(measured["input_tp"]) + loudness - float(measured["input_i"]) > TRUE_PEAK:
        # Otherwise the peaks would be too high, and loudnorm adjusts the volume
        # as it goes, which ends up below the target; measure that and make up for it.
        result = measure(path, filters + normalising)
        if result:
            normalising[0][1]["offset"] = round(
                float(measured["target_offset"]) + loudness - float(result["input_i"]), 2)
    return filters + normalising


def measure(path: str, filters: list = ()):
    """loudnorm's measurement of the sound after the given filters, or None for silence."""
    chain = audio_filter_text([*filters, ("loudnorm", {"I": LOUDNESS, "TP": TRUE_PEAK,
                                                       "print_format": "json"})])
    result = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn", "-sn", "-dn",
                             "-af", chain, "-f", "null", "-"], capture_output=True)
    found = re.findall(r"\{[^{}]*\}", result.stderr.decode("utf-8", "replace"))
    if result.returncode != 0 or not found:
        raise RuntimeError(result.stderr.decode("utf-8", "replace")[-2000:])
    measured = json.loads(found[-1])
    if not all(math.isfinite(float(measured[key]))
               for key in ("input_i", "input_tp", "input_lra", "input_thresh")):
        return None
    return measured


def audio_filter_text(filters: list) -> str:
    """The filters as text for -af, e.g. for ffplay."""
    return ",".join(f"{name}=" + ":".join(f"{key}={value}" for key, value in arguments.items())
                    for name, arguments in filters)


def sample_rate(path: str) -> int:
    audio = [s for s in ffmpeg.probe(path)["streams"] if s["codec_type"] == "audio"]
    return int(audio[0]["sample_rate"]) if audio else 48000


if __name__ == "__main__":
    video, denoise, normalise = sys.argv[1], sys.argv[2] == "1", sys.argv[3] == "1"
    print(json.dumps(audio_filters(video, denoise, normalise)))
