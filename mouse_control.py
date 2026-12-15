"""Startpunt voor achtergrond-muisbesturing buiten de sandbox (tabbladen, desktop & games)."""

from __future__ import annotations

import argparse
import sys

from hand_sandbox.background_app import run_background_mouse


def main() -> int:
    parser = argparse.ArgumentParser(
        description="HandMouse: bestuur je echte OS-muis op de achtergrond (tabbladen & games)."
    )
    parser.add_argument(
        "--mode",
        choices=("abs", "rel"),
        default="abs",
        help="'abs' voor desktop/tabbladen/2D-games (standaard), 'rel' voor 3D-games (mouse-look)",
    )
    parser.add_argument("--camera", type=int, default=0, help="Webcam-index (standaard: 0)")
    parser.add_argument("--screen-width", type=int, default=None, help="Schermbreedte (standaard: auto)")
    parser.add_argument("--screen-height", type=int, default=None, help="Schermhoogte (standaard: auto)")
    parser.add_argument(
        "--sensitivity",
        type=float,
        default=1.5,
        help="Gevoeligheid in 'rel'-modus (standaard: 1.5)",
    )
    parser.add_argument("--margin-x", type=float, default=0.18, help="Horizontale kader-marge (standaard: 0.18)")
    parser.add_argument("--margin-y", type=float, default=0.18, help="Verticale kader-marge (standaard: 0.18)")
    parser.add_argument(
        "--deadzone",
        type=float,
        default=3.0,
        help="Deadzone in pixels tegen stilstand-jitter (standaard: 3.0)",
    )
    parser.add_argument(
        "--min-cutoff",
        type=float,
        default=0.55,
        help="OneEuroFilter min_cutoff in Hz; lager = rustiger bij stilstand (standaard: 0.55)",
    )
    parser.add_argument(
        "--beta",
        type=float,
        default=1.2,
        help="OneEuroFilter beta; hoger = snellere respons bij snelle beweging (standaard: 1.2)",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Toon een klein debug-cameravenster om je handpositie te checken",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Log statuswisselingen (HOVER/PINCH/PAUSED) in de terminal",
    )
    args = parser.parse_args()

    try:
        run_background_mouse(
            camera_index=args.camera,
            screen_width=args.screen_width,
            screen_height=args.screen_height,
            mode=args.mode,
            sensitivity=args.sensitivity,
            margin_x=args.margin_x,
            margin_y=args.margin_y,
            deadzone_px=args.deadzone,
            min_cutoff=args.min_cutoff,
            beta=args.beta,
            preview=args.preview,
            verbose=args.verbose,
        )
    except (RuntimeError, ValueError) as exc:
        print(f"\n[Fout] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
