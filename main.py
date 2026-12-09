#!/usr/bin/env python3
"""Hand Vela's keyframe sheet to the judge (v2).

The pilot itself (video.mp4) and the program that generated every frame
and note (render.py) sit beside this file. The sandbox run only needs
the 4x2 sheet of eight sampled stills, copied to the entry image path.
"""
import os
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHEET = HERE / "keyframes.jpg"


def main() -> None:
    target_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    target_dir.mkdir(parents=True, exist_ok=True)
    destination = target_dir / "entry.png"
    shutil.copyfile(SHEET, destination)
    print(destination)


if __name__ == "__main__":
    main()
