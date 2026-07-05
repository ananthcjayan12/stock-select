from __future__ import annotations

from typing import Any

from mav_schema import V2_SAFE_OBJECT_SLOTS
from mav_schema import load_continuity_registry
from mav_schema import load_manifest
from mav_schema import load_motion_grammars


def _choreography_contract_text(manifest: dict[str, Any]) -> str:
    assets = [
        {
            "id": item["id"],
            "variants": item["variants"],
            "palettes": item["palettes"],
            "animation_presets": item["animation_presets"],
            "tags": item.get("tags", []),
        }
        for item in manifest["assets"]
    ]
    return (
        "Scene shells: editorial_stage, data_stage, document_stage, network_stage, timeline_stage, "
        "map_stage, full_frame_type_stage, evidence_stage, cause_effect_stage.\n"
        f"V2 object slots: {sorted(V2_SAFE_OBJECT_SLOTS)}. Use each slot at most once per scene. "
        "Do not use top, card_1, card_2, card_3, node_1, node_2, or node_3 in choreography v2.\n"
        "Allowed actions: reveal, hide, move, scale, rotate, draw_connection, erase_connection, highlight, "
        "underline, annotate, count_to, replace_value, compare_values, group, ungroup, compress, expand, "
        "collapse, transform_role, mask_reveal, paper_cover, paper_remove, stamp, interrupt, focus, defocus, "
        "bring_forward, send_backward, trace_path, follow_path, split, merge, reorder, carry_to_next_scene.\n"
        "Camera sequence intents: locked, locked_then_focus, follow_target, push_to_transition, zoom_into_detail, "
        "camera_follow_axis, controlled_parallax.\n"
        "Asset compatibility rule: for every object, copy element_id, variant, palette, and animation exactly from that asset's entry below. "
        "Never use a palette, variant, or animation as a general default; if it is not listed for that exact asset, it is invalid.\n"
        f"Motion grammars JSON: {load_motion_grammars()}\n"
        f"Continuity registry JSON: {load_continuity_registry()}\n"
        f"Assets JSON: {assets}"
    )


def _vox_reference_rules() -> str:
    return (
        "Reference-derived motion rules from VOX_REFERENCE_MOTION_ANALYSIS.md:\n"
        "1. Build compositions through setup, development, and payoff; do not just enter and hold objects.\n"
        "2. Use timelines, axes, objects, paper cards, and lines as continuity carriers across scene boundaries.\n"
        "3. Use text as punctuation or concise editorial framing, not as a paragraph or financial slide heading.\n"
        "4. Make evidence appear progressively: axis first, then number/object, then annotation/payoff.\n"
        "5. Let objects change role: number to chart line, chart line to timeline, document to warning stamp.\n"
        "6. Use camera movement only when it follows an object, axis, detail, or transition target.\n"
        "7. Prefer motivated transitions through existing on-screen objects over hard resets.\n"
        "8. Avoid three labeled cards unless the narration truly compares three parallel things.\n"
        "9. Include at least one document annotation, one cause-and-effect diagram, and one object transformation.\n"
        "10. Keep meaningful visual action in the final 40 percent of each major scene."
    )


def _choreography_scene_plan_schema() -> dict[str, Any]:
    string_array = {"type": "array", "items": {"type": "string"}}
    empty_object = {"type": "object", "additionalProperties": False, "properties": {}}
    continuity_in = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "source_role": {"type": "string"},
            "target": {"type": "string"},
            "source_object": {"type": "string"},
        },
    }
    continuity_out = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "source_object": {"type": "string"},
            "transfer_role": {"type": "string"},
            "role": {"type": "string"},
            "next_scene_target": {"type": "string"},
        },
    }
    transition_out = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "type": {"type": "string"},
            "source": {"type": "string"},
            "target": {"type": "string"},
        },
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "version": {"type": "string", "description": "Must be exactly 2.0."},
            "planner_mode": {"type": "string", "description": "Must be exactly choreography_v2_claude."},
            "run_id": {"type": "string"},
            "title": {"type": "string"},
            "duration": {"type": "number"},
            "scenes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "id": {"type": "string"},
                        "start": {"type": "number"},
                        "duration": {"type": "number"},
                        "narration_ids": string_array,
                        "visual_thesis": {"type": "string"},
                        "scene_shell": {"type": "string"},
                        "layout_variant": {"type": "string"},
                        "motion_grammar": {"type": "string"},
                        "initial_state": empty_object,
                        "objects": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "id": {"type": "string"},
                                    "role": {"type": "string"},
                                    "element_id": {"type": "string"},
                                    "variant": {"type": "string"},
                                    "palette": {"type": "string"},
                                    "animation": {"type": "string"},
                                    "slot": {"type": "string", "enum": sorted(V2_SAFE_OBJECT_SLOTS)},
                                    "label": {"type": "string"},
                                },
                                "required": ["id", "role", "element_id", "variant", "palette", "animation", "slot", "label"],
                            },
                        },
                        "actions": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "at": {"type": "number"},
                                    "action": {"type": "string"},
                                    "target": {"type": "string"},
                                    "from": {"type": "string"},
                                    "to": {"type": "string"},
                                    "against": {"type": "string"},
                                    "value": {"type": "string"},
                                    "text": {"type": "string"},
                                    "role": {"type": "string"},
                                },
                                "required": ["at", "action", "target"],
                            },
                        },
                        "display_text": {
                            "type": "object",
                            "additionalProperties": False,
                            "properties": {
                                "headline": {"type": "string"},
                                "support": {"type": "string"},
                                "supporting_text": {"type": "string"},
                                "kicker": {"type": "string"},
                            },
                            "required": ["headline", "support"],
                        },
                        "continuity_in": continuity_in,
                        "continuity_out": continuity_out,
                        "camera_sequence": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "from": {"type": "number"},
                                    "to": {"type": "number"},
                                    "intent": {"type": "string"},
                                    "target": {"type": "string"},
                                },
                                "required": ["from", "to", "intent"],
                            },
                        },
                        "transition_out": transition_out,
                    },
                    "required": [
                        "id",
                        "start",
                        "duration",
                        "narration_ids",
                        "visual_thesis",
                        "scene_shell",
                        "layout_variant",
                        "motion_grammar",
                        "initial_state",
                        "objects",
                        "actions",
                        "display_text",
                        "continuity_in",
                        "continuity_out",
                        "camera_sequence",
                        "transition_out",
                    ],
                },
            },
        },
        "required": ["version", "planner_mode", "run_id", "title", "duration", "scenes"],
    }


def plan_choreography_scenes(input_payload: dict[str, Any], narration: dict[str, Any], timing: dict[str, Any], *, use_model: bool = False) -> dict[str, Any]:
    manifest = load_manifest()
    if not use_model:
        raise RuntimeError("Choreography v2 requires an AI scene planner. Local code validates and renders the plan; it does not invent video choreography.")
    from mav_models import call_anthropic_json

    generated = call_anthropic_json(
        task="scene_plan",
        system=(
            "You are the MAV motion director. Return strict JSON only. "
            "Do not create a slide. Do not place several icons beside a headline and stop. "
            "Every scene must change meaningfully over time and must contain setup, development, and payoff. "
            "Use the supplied narration, timing, raw numbers, grounded research, and target context to decide the visual thesis for each scene. "
            "Choose motion grammars before choosing assets. Use SVG assets as actors in visual sentences. "
            "Use only the approved scene shells, motion grammars, continuity roles, action names, camera intents, SVG IDs, variants, palettes, slots, and transitions. "
            "Do not write HTML, CSS, JavaScript, raw SVG, SVG path data, coordinates, markdown, or remote asset URLs. "
            "Do not generate semantic SVG artwork. Do not use arbitrary one-off instructions. "
            "Use text sparingly: headline is usually 2-6 words, support is usually 2-8 words, and numerical details should be animated evidence. "
            "Do not repeat the narration sentence on screen. Do not create earnings-slide language. "
            "Do not put a persistent title in the upper-left of every scene. After the opening beat, prefer no headline or a brief transition phrase; put labels and notes near the object they explain. "
            "Do not make display_text the primary visual explanation. The scene should still make sense if display_text is removed. "
            "Time object reveals to narration meaning: avoid revealing major icons in the first 0.5 seconds unless the spoken phrase already names them. Prefer revealing key actors 0.5-1.0 seconds later than the scene start, then develop them with connections, movement, or transformation. "
            "At least half of scene boundaries must carry a visual object, line, number, shape, color, mask, or camera continuity. "
            "Do not reset the full composition at every paragraph. Do not use slow push as the primary source of motion. "
            "Do not repeat the same shell or motion grammar in adjacent scenes. "
            "Camera_sequence is evaluated as one continuous list across the whole video, scene by scene. Never use the same camera intent more than twice in a row, including across scene boundaries. "
            "The scenes must include motion_grammar 'cause_and_effect' at least once, 'document_annotation' at least once, and either motion_grammar 'object_transformation' or a transform_role action at least once. "
            "Within a scene, every object must use a unique slot from hero, left, center, right, bottom. Never put two objects in the same slot. Never use top/card/node slots in v2. "
            "Return schema: version, planner_mode, run_id, title, duration, scenes. "
            "Each scene must include id, start, duration, narration_ids, visual_thesis, scene_shell, layout_variant, motion_grammar, initial_state, objects, actions, display_text, continuity_in, continuity_out, camera_sequence, transition_out. "
            "Object keys: id, role, element_id, variant, palette, animation, slot, label. "
            "Action keys: at, action, target plus grammar-specific fields such as from, to, against, value, text, role. "
            "Action fields from, to, and value must be strings when present, even for displayed numbers. "
            "Camera keys: from, to, intent, optional target. "
            "continuity_in and continuity_out must be JSON objects, never strings. transition_out must be a JSON object, never a string. "
            "Use version '2.0' and planner_mode 'choreography_v2_claude'."
        ),
        user=(
            f"{_vox_reference_rules()}\n\n"
            "Current MAV gap closure requirements:\n"
            "- Replace template/headline/icon layouts with visual theses and internal timed actions.\n"
            "- Use object transformations, cause-and-effect diagrams, animated numerical evidence, document annotation, and motivated transitions.\n"
            "- Use the exact motion_grammar id cause_and_effect for at least one cause-and-effect scene.\n"
            "- Keep object and shape continuity between scenes whenever possible.\n"
            "- Avoid static labeled icons as the explanatory mechanism.\n\n"
            "Required schema details that must not be simplified:\n"
            "- For each object, choose palette, variant, and animation only from that object's own Assets JSON entry. Example: finance.bar_chart supports ink_teal and ink_orange only; legal.gavel supports ink, ink_teal, and ink_yellow only.\n"
            "- Slot layout examples: two objects use left/right; three objects use left/center/right; four objects use left/center/right/bottom; one hero object uses hero. Never reuse center for two objects.\n"
            "- display_text may include headline and support, but headline should be empty or a short transition cue after the first scene unless the text itself is the visual event.\n"
            "- continuity_in example: {\"source_role\":\"chart_line\",\"target\":\"valuation_axis\"}; use {} when none.\n"
            "- continuity_out example: {\"source_object\":\"actual_eps\",\"transfer_role\":\"chart_line\",\"next_scene_target\":\"revenue_curve\"}; use {} on the final scene.\n"
            "- transition_out example: {\"type\":\"number_to_object\",\"source\":\"actual_eps\",\"target\":\"revenue_curve\"}; use {\"type\":\"none\"} on the final scene.\n"
            "- object reveal actions should usually start at >=0.7s unless the object is already visible from continuity_in.\n"
            "- Use annotations, underlines, paths, stamps, and counters near objects instead of upper-left slide headings.\n\n"
            f"Input:\n{input_payload}\n\n"
            f"Narration:\n{narration}\n\n"
            f"Timing:\n{timing}\n\n"
            f"Contracts:\n{_choreography_contract_text(manifest)}\n\n"
            "Return strict JSON only."
        ),
        max_tokens=14000,
        output_schema=_choreography_scene_plan_schema(),
    )
    if generated is None:
        raise RuntimeError("Claude scene planner did not return a choreography plan. No local fallback will be generated.")
    return generated


def repair_choreography_scenes_with_model(
    candidate: dict[str, Any],
    violations: list[Any],
    input_payload: dict[str, Any],
    narration: dict[str, Any],
    timing: dict[str, Any],
) -> dict[str, Any]:
    """Ask Claude to repair a failed v2 plan without local creative rewriting."""
    manifest = load_manifest()
    from mav_models import call_anthropic_json

    violation_payload = [violation.to_dict() if hasattr(violation, "to_dict") else violation for violation in violations]
    generated = call_anthropic_json(
        task="scene_plan",
        system=(
            "You are the MAV scene-plan repair director. Return one repaired scene_plan_v2 JSON object only. "
            "Do not write HTML, CSS, JavaScript, SVG paths, remote assets, markdown, commentary, or explanations. "
            "Preserve the narration_ids, scene count, scene order, start times, durations, title, run_id, and audio duration unless a violation explicitly concerns timing. "
            "Repair only the fields needed to pass the supplied violations and renderer contract. "
            "Fix bad palettes, variants, and animations by choosing values from the exact asset entry in Assets JSON. "
            "Fix layout collisions by assigning unique v2 object slots from hero, left, center, right, bottom. "
            "If violations include DUPLICATE_V2_SLOT, UNSUPPORTED_V2_SLOT, V2_SLOT_COLLISION, or ILLEGAL_COLLISION, change the object slots until each scene uses unique supported slots and no slot boxes collide. "
            "Never use top, card, or node slots in v2. "
            "Fix REPEATED_CAMERA_BEHAVIOR by reading every camera_sequence in scene order as one continuous sequence and changing camera intents so no intent appears more than twice consecutively, including across scene boundaries. "
            "If MISSING_CAUSE_EFFECT appears, convert the most suitable existing data_stage/network_stage scene to motion_grammar cause_and_effect and make the roles/actions match cause -> effect. "
            "If any PRESENTATION_RISK warning appears, repair the plan by adding or replacing timed actions inside the existing scene: use trace_path, draw_connection, annotate, count_to, interrupt, stamp, underline, compare_values, transform_role, collapse, or highlight as appropriate. "
            "Do not turn this into a slide or add persistent upper-left titles."
        ),
        user=(
            "Repair this candidate scene plan using the exact violations.\n\n"
            f"Violations:\n{violation_payload}\n\n"
            f"Candidate scene_plan_v2:\n{candidate}\n\n"
            f"Input:\n{input_payload}\n\n"
            f"Narration:\n{narration}\n\n"
            f"Timing:\n{timing}\n\n"
            f"Contracts:\n{_choreography_contract_text(manifest)}\n\n"
            "Return the complete repaired scene_plan_v2 JSON only."
        ),
        max_tokens=14000,
        output_schema=_choreography_scene_plan_schema(),
    )
    if generated is None:
        raise RuntimeError("Claude scene-plan repair did not return JSON.")
    return generated
