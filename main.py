#!/usr/bin/env python3
"""Deliver the keyframe sheet of Vela's Astral Age pilot to the judge.

video.mp4 and render.py (the program that generated every frame and
note) live beside this file; the sandbox run only copies the 4x2 sheet
of eight sampled stills to the entry image path and prints it.
"""
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> None:
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / "entry.png"
    shutil.copyfile(ROOT / "keyframes.jpg", target)
    print(target)


if __name__ == "__main__":
    main()
