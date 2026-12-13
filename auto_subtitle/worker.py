"""Speech recognition as a separate process for the graphical interface.

Started as `python -m auto_subtitle.worker '<json options>'`. A process of its
own can be stopped at any moment, and takes its memory with it. It reports with
one JSON object per line on stdout: {"stage", "fraction"}, then {"segments"}
or {"error"}.
"""
import json
import sys


def main():
    options = json.loads(sys.argv[1])
    out, sys.stdout = sys.stdout, sys.stderr  # keep other output apart

    def report(**message):
        print(json.dumps(message), file=out, flush=True)

    try:
        report(stage="start", fraction=None)
        from .transcribe import extract_audio, load_model, model_for_task, transcribe
        audio = extract_audio(options.pop("video"))
        model = load_model(
            model_for_task(options.pop("model"), options["task"]),
            on_download=lambda fraction: report(stage="download", fraction=fraction))
        report(stage="listen", fraction=0)
        report(segments=transcribe(
            model, audio, **options,
            on_progress=lambda fraction: report(stage="listen", fraction=fraction)))
    except Exception as error:
        report(error=f"{type(error).__name__}: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
