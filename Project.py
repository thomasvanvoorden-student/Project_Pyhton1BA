"""Startpunt voor de HandGrab virtuele objecten-sandbox."""

from __future__ import annotations

import argparse
import sys

from hand_sandbox.app import run_sandbox

def main() -> int:
    parser = argparse.ArgumentParser(
        description="HandGrab Sandbox: test visuele handherkenning en drag-and-drop."
    )
    parser.add_argument("--camera", type=int, default=0, help="Webcam-index (standaard: 0)")
    parser.add_argument("--width", type=int, default=1280, help="Canvas-breedte in pixels")
    parser.add_argument("--height", type=int, default=720, help="Canvas-hoogte in pixels")
    args = parser.parse_args()

    try:
        run_sandbox(camera_index=args.camera, width=args.width, height=args.height)
    except RuntimeError as exc:
        print(f"\n[Fout] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
