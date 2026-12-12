"""Speech recognition with faster-whisper: turn a video into timed text."""
import ctypes
import glob
import os

import ctranslate2
import ffmpeg
import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.utils import available_models, download_model

SAMPLE_RATE = 16_000
# The distilled variants only understand English, so they are not offered
MODELS = [name for name in available_models() if not name.startswith("distil")]


def load_model(name: str) -> WhisperModel:
    """Load a Whisper model on the GPU if there is a usable one, else on the CPU.
    The model is downloaded the first time it is used."""
    path = _model_path(name)
    if ctranslate2.get_cuda_device_count() > 0:
        try:
            _load_cuda_libraries()
            return WhisperModel(path, device="cuda", compute_type="int8_float16")
        except (OSError, RuntimeError, ValueError) as error:
            print(f"Can't use the graphics card, using the CPU instead ({error}).")
    return WhisperModel(path, device="cpu", compute_type="int8")


def extract_audio(path: str) -> np.ndarray:
    """Audio of a video as 16 kHz mono samples, the format Whisper expects."""
    # faster-whisper could read the file itself, but its audio loader doesn't
    # work with current PyAV versions, and ffmpeg is needed for burning in anyway
    samples, _ = ffmpeg.input(path).output(
        "pipe:", format="s16le", acodec="pcm_s16le", ac=1, ar=SAMPLE_RATE
    ).run(capture_stdout=True, capture_stderr=True)
    return np.frombuffer(samples, np.int16).astype(np.float32) / 32768


def transcribe(model: WhisperModel, audio: np.ndarray, task: str = "transcribe",
               language: str = None, initial_prompt: str = None,
               carry_initial_prompt: bool = True, word_timestamps: bool = True,
               verbose: bool = False) -> list:
    """Return segments as dicts with start, end, text and (optionally) words."""
    # hotwords are added to the prompt of every 30-second window, whereas
    # initial_prompt only influences the beginning
    hint = {"hotwords" if carry_initial_prompt else "initial_prompt": initial_prompt}
    found, _ = model.transcribe(
        audio, task=task, language=language, word_timestamps=word_timestamps,
        log_progress=not verbose, **hint)

    segments = []
    for segment in found:  # the recognition happens while iterating
        if verbose:
            print(f"[{segment.start:.2f} --> {segment.end:.2f}] {segment.text}")
        segments.append({
            "start": segment.start, "end": segment.end, "text": segment.text,
            "words": [{"word": w.word, "start": w.start, "end": w.end,
                       "probability": w.probability} for w in segment.words or []],
        })
    return segments


def _model_path(name: str) -> str:
    # look on disk first, so that no internet connection is needed (or used)
    # once a model has been downloaded
    try:
        path = download_model(name, local_files_only=True)
        if os.path.exists(os.path.join(path, "model.bin")):
            return path
    except FileNotFoundError:
        pass
    print(f"Downloading the '{name}' model. This is only necessary once.")
    return download_model(name)


def _load_cuda_libraries():
    """Load NVIDIA's libraries from the pip package of the 'gpu' extra, where
    CTranslate2 doesn't find them by itself, or else from the system."""
    try:
        import nvidia
        folders = list(nvidia.__path__)
    except ImportError:
        folders = []
    for library in ("libcublasLt.so.12", "libcublas.so.12"):
        bundled = [f for folder in folders for f in glob.glob(f"{folder}/cublas/lib/{library}")]
        ctypes.CDLL(bundled[0] if bundled else library, mode=ctypes.RTLD_GLOBAL)
