from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from mav_schema import V2_SLOT_BOXES, read_json, write_json


def _intersection(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    x = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    y = max(0.0, min(ay2, by2) - max(ay1, by1))
    return x * y


def layout_qa_v2(run_path: Path) -> dict[str, Any]:
    plan = read_json(run_path / "scene_plan_v2.json")
    violations = []
    safe = (80, 64, 1840, 1016)
    for scene in plan["scenes"]:
        boxes = []
        headline = str(scene.get("display_text", {}).get("headline", ""))
        if len(headline) > 34:
            violations.append({"code": "TEXT_BUDGET", "scene_id": scene["id"], "slot": "headline", "message": "headline exceeds v2 editorial budget"})
        boxes.append(("headline", V2_SLOT_BOXES["headline"]))
        if scene.get("display_text", {}).get("supporting"):
            boxes.append(("supporting", V2_SLOT_BOXES["supporting"]))
        for obj in scene.get("objects", []):
            slot = obj.get("slot", "center")
            if slot not in V2_SLOT_BOXES:
                violations.append({"code": "UNSUPPORTED_V2_SLOT", "scene_id": scene["id"], "slot": slot, "message": f"{slot} is not a supported v2 slot"})
                continue
            box = V2_SLOT_BOXES[slot]
            boxes.append((slot, box))
        for name, box in boxes:
            if box[0] < safe[0] or box[1] < safe[1] or box[2] > safe[2] or box[3] > safe[3]:
                violations.append({"code": "SAFE_AREA_EXIT", "scene_id": scene["id"], "slot": name, "message": f"{name} leaves safe area"})
        for index, (name_a, box_a) in enumerate(boxes):
            for name_b, box_b in boxes[index + 1:]:
                if name_a in {"headline", "supporting"} and name_b in {"headline", "supporting"}:
                    continue
                inter = _intersection(box_a, box_b)
                area = max(1.0, (box_a[2] - box_a[0]) * (box_a[3] - box_a[1]))
                if inter / area > 0.25:
                    violations.append({"code": "ILLEGAL_COLLISION", "scene_id": scene["id"], "slot": name_a, "message": f"{name_a} collides with {name_b}"})
    report = {
        "status": "passed" if not violations else "failed",
        "sampling": "deterministic_geometry_v2_choreography",
        "violations": violations,
    }
    write_json(run_path / "validation" / "layout_validation_v2.json", report)
    return report


def main() -> None:
    from mav_schema import run_dir

    parser = argparse.ArgumentParser(description="Run MAV v2 layout QA locally without calling APIs.")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()
    report = layout_qa_v2(run_dir(args.run_id))
    print(f"Layout QA: {report['status']}")
    if report["violations"]:
        print(report["violations"])


if __name__ == "__main__":
    main()
