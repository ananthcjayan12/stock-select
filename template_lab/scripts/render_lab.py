from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from lab_common import LAB_ROOT, LOGS_DIR, PROJECT_DIR, PROFILES, RENDERS_DIR, TEMPLATES, ensure_tooling, hyperframes_bin, node_env, validate_config, verify_media


def render_one(template_id: str, profile_name: str) -> dict:
    cfg = validate_config(template_id)
    profile = PROFILES[profile_name]
    out_dir = RENDERS_DIR / profile_name
    out_dir.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{template_id}.mp4"
    capture_path = out_path
    if profile_name == "draft":
        capture_path = out_dir / f".{template_id}_native.mp4"
    log_path = LOGS_DIR / f"{template_id}_{profile_name}.log"
    cmd = [
        str(hyperframes_bin()),
        "render",
        "-c",
        TEMPLATES[template_id]["html"],
        "-o",
        str(capture_path),
        "--format",
        "mp4",
        "--fps",
        str(profile["fps"]),
        "--quality",
        profile["quality"],
        "--workers",
        "1",
        "--browser-timeout",
        "180",
        "--protocol-timeout",
        "600000",
        "--player-ready-timeout",
        "120000",
        "--low-memory-mode",
        str(PROJECT_DIR),
    ]
    if profile["resolution"]:
        cmd[2:2] = ["--resolution", profile["resolution"]]
    with log_path.open("w", encoding="utf-8") as log:
        log.write("$ " + " ".join(cmd) + "\n\n")
        proc = subprocess.run(cmd, cwd=LAB_ROOT, env=node_env(), text=True, stdout=log, stderr=subprocess.STDOUT)
    if proc.returncode != 0:
        tail = "\n".join(log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-40:])
        raise RuntimeError(f"HyperFrames failed for {template_id} ({profile_name}); log: {log_path}\n{tail}")
    if profile_name == "draft":
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(capture_path),
                "-vf",
                f"scale={profile['width']}:{profile['height']},fps={profile['fps']}",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(out_path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    return verify_media(out_path, width=profile["width"], height=profile["height"], fps=profile["fps"], duration=float(cfg["duration"]))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Render Template Lab compositions.")
    parser.add_argument("template", choices=["all", *TEMPLATES.keys()])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--draft", action="store_true")
    mode.add_argument("--final", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    profile = "draft" if args.draft else "final"
    ensure_tooling()
    selected = list(TEMPLATES) if args.template == "all" else [args.template]
    summaries = []
    for template_id in selected:
        print(f"Rendering {template_id} ({profile})...")
        summary = render_one(template_id, profile)
        summaries.append(summary)
        print(f"OK {summary['path']} {summary['width']}x{summary['height']} {summary['fps']}fps {summary['duration']}s")
    print("Render summary:")
    for item in summaries:
        print(f"- {item['path']} :: {item['width']}x{item['height']} {item['fps']}fps {item['duration']}s")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
