from __future__ import annotations

import argparse
from datetime import datetime, timezone

from mav_schema import read_json, run_dir, sha256_file, write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Freeze an approved MAV preview.")
    parser.add_argument("--run-id", required=True)
    return parser.parse_args()


def approve(run_id: str) -> dict:
    path = run_dir(run_id)
    manifest_path = path / "preview_manifest_v2.json"
    manifest = read_json(manifest_path)
    approval = {
        "status": "approved",
        "approved_at": datetime.now(timezone.utc).isoformat(),
        "run_id": manifest["run_id"],
        "hashes": {
            **manifest["hashes"],
            "preview_manifest_v2": sha256_file(manifest_path),
        },
    }
    write_json(path / "approval.json", approval)
    return approval


def main() -> None:
    approval = approve(parse_args().run_id)
    print(f"MAV preview approved: {approval['run_id']}")


if __name__ == "__main__":
    main()
