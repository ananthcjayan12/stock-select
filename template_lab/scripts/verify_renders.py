from __future__ import annotations

import argparse

from lab_common import PROFILES, RENDERS_DIR, TEMPLATES, validate_config, verify_media


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify existing Template Lab renders.")
    parser.add_argument("--profile", choices=PROFILES.keys(), default="draft")
    args = parser.parse_args()
    profile = PROFILES[args.profile]
    for template_id, spec in TEMPLATES.items():
        cfg = validate_config(template_id)
        path = RENDERS_DIR / args.profile / f"{template_id}.mp4"
        summary = verify_media(path, width=profile["width"], height=profile["height"], fps=profile["fps"], duration=float(cfg["duration"]))
        print(f"{template_id}: {summary['width']}x{summary['height']} {summary['fps']}fps {summary['duration']}s")


if __name__ == "__main__":
    main()
