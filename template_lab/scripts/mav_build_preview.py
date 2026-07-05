from __future__ import annotations

import html
import argparse
from pathlib import Path
from typing import Any

from mav_schema import dependency_hashes, read_json, sha256_file, sha256_text, write_json


def _action_data(scene: dict[str, Any]) -> str:
    return html.escape(json_dumps(scene.get("actions", [])))


def json_dumps(payload: Any) -> str:
    import json

    return json.dumps(payload, separators=(",", ":"), ensure_ascii=True)


def _v2_asset_host(obj: dict[str, Any]) -> str:
    return (
        f'<div id="{html.escape(obj["id"])}" class="mav-v2-object mav-v2-role-{html.escape(obj.get("role", "object"))} mav-slot-{html.escape(obj.get("slot", "center"))}" '
        f'data-actor-id="{html.escape(obj["id"])}" data-qa-role="semantic-object" data-qa-required="true" data-qa-collision-group="foreground" '
        f'data-editorial-svg="{html.escape(obj["element_id"])}" '
        f'data-variant="{html.escape(obj.get("variant", "default"))}" '
        f'data-palette="{html.escape(obj.get("palette", "ink"))}" '
        f'data-animation="{html.escape(obj.get("animation", "paper_drop"))}" '
        f'data-label="{html.escape(obj.get("label", ""))}" '
        f'data-aria-label="{html.escape(obj.get("label") or obj["element_id"])}"></div>'
    )


def _v2_scene_html(scene: dict[str, Any], *, isolated: bool = False) -> str:
    display = scene.get("display_text", {})
    duration = float(scene.get("duration", 0))
    style = "" if isolated else f' style="--scene-start:{scene["start"]}s;--scene-duration:{duration}s"'
    objects = "\n".join(_v2_asset_host(obj) for obj in scene.get("objects", []))
    actions = _action_data(scene)
    headline = html.escape(str(display.get("headline", "")))
    support = html.escape(str(display.get("support", display.get("supporting", display.get("supporting_text", "")))))
    thesis = html.escape(str(scene.get("visual_thesis", "")))
    return f"""
      <section class="mav-scene mav-v2-scene mav-shell-{html.escape(scene["scene_shell"])} mav-grammar-{html.escape(scene["motion_grammar"])} mav-variant-{html.escape(scene.get("layout_variant", "default"))}" data-scene-id="{html.escape(scene["id"])}" data-start="{scene["start"]}" data-duration="{duration}" data-actions="{actions}"{style}>
        <div class="paper-bg"></div>
        <div class="camera">
          <div class="mav-v2-stage">
            <div class="mav-v2-thesis" data-qa-role="visual-thesis">{thesis}</div>
            <div class="mav-v2-headline" data-fit-text="true" data-font-max="82" data-font-min="36" data-max-lines="2" data-qa-role="primary-headline" data-qa-required="true" data-qa-collision-group="foreground">{headline}</div>
            <div class="mav-v2-support">{support}</div>
            <div class="mav-v2-axis" data-actor-id="scene_axis"></div>
            <svg class="mav-v2-connections" viewBox="0 0 1920 1080" aria-hidden="true"></svg>
            <div class="mav-v2-object-layer">{objects}</div>
            <div class="mav-v2-annotation" data-actor-id="annotation"></div>
            <div class="mav-v2-stamp" data-actor-id="stamp_mark"></div>
            <div class="mav-v2-question" data-actor-id="unresolved_tension">?</div>
          </div>
        </div>
        <div class="grain"></div>
        <div class="vignette"></div>
      </section>
    """


def _html_document(*, title: str, body: str, project_prefix: str, duration: float, scene_id: str | None = None, audio_src: str | None = None) -> str:
    audio = f'<audio id="mav-audio" src="{html.escape(audio_src)}" preload="auto"></audio>' if audio_src else ""
    controls = ""
    if audio_src:
        controls = """
        <div class="mav-controls" data-html2canvas-ignore="true">
          <button type="button" id="mav-play">Play</button>
          <button type="button" id="mav-pause">Pause</button>
          <button type="button" id="mav-restart">Restart</button>
          <input id="mav-seek" type="range" min="0" max="{duration}" step="0.01" value="0">
          <span id="mav-time">0.00s</span>
          <button type="button" id="mav-mute">Mute</button>
        </div>
        """.format(duration=duration)
    return f"""<!doctype html>
<html>
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{html.escape(title)}</title>
    <link rel="icon" href="data:,">
    <link rel="stylesheet" href="{project_prefix}/css/tokens.css">
    <link rel="stylesheet" href="{project_prefix}/css/common.css">
    <link rel="stylesheet" href="{project_prefix}/css/editorial_svg.css">
    <style>
      body {{ margin:0; background:#28251f; overflow:hidden; }}
      .mav-scene {{ position:absolute; inset:0; overflow:hidden; opacity:0; background:var(--paper); }}
      .mav-scene:first-of-type {{ opacity:1; }}
      .mav-scene-panel {{ position:absolute; left:120px; top:100px; width:1680px; height:880px; }}
      .mav-text {{ position:absolute; color:var(--ink); letter-spacing:0; overflow:visible; }}
      .mav-kicker {{ left:8px; top:0; font:700 26px/1.1 var(--sans); color:var(--muted-ink); text-transform:uppercase; }}
      .mav-headline {{ left:0; top:72px; width:900px; height:260px; font-family:var(--serif); font-weight:700; line-height:.96; }}
      .mav-supporting_text {{ left:4px; top:340px; width:620px; height:92px; font:700 30px/1.15 var(--sans); color:var(--muted-ink); }}
      .mav-object-layer {{ position:absolute; inset:0; }}
      .mav-object.editorial-svg-wrap {{ position:absolute; }}
      .mav-slot-center {{ left:1040px; top:250px; width:420px; height:420px; }}
      .mav-slot-hero {{ left:1000px; top:190px; width:510px; height:510px; }}
      .mav-slot-left, .mav-slot-card_1, .mav-slot-node_1 {{ left:720px; top:470px; width:310px; height:310px; }}
      .mav-slot-right, .mav-slot-card_3, .mav-slot-node_3 {{ left:1320px; top:470px; width:310px; height:310px; }}
      .mav-slot-card_2, .mav-slot-node_2 {{ left:1020px; top:350px; width:330px; height:330px; }}
      .mav-template-three_card_compare .mav-headline {{ width:760px; }}
      .mav-template-document_board .mav-scene-panel::before {{ content:""; position:absolute; left:760px; top:80px; width:600px; height:650px; background:var(--paper-card); border:12px solid #fff8e8; box-shadow:var(--soft-shadow); transform:rotate(-1.5deg); }}
      .mav-template-supply_chain .mav-supporting_text::after {{ content:""; display:block; width:360px; height:8px; margin-top:22px; background:var(--teal); }}
      .mav-fit-failed {{ outline:8px solid rgba(211,55,48,.8); }}
      .mav-flash {{ position:absolute; inset:0; background:var(--yellow); opacity:0; z-index:40; }}
      .mav-controls {{ position:fixed; left:50%; bottom:18px; z-index:9999; transform:translateX(-50%); display:flex; align-items:center; gap:10px; width:min(980px, calc(100vw - 32px)); padding:10px 12px; background:rgba(23,23,20,.88); color:#f6f0df; border:1px solid rgba(246,240,223,.18); border-radius:6px; box-shadow:0 12px 32px rgba(0,0,0,.24); font:14px/1 var(--sans); }}
      .mav-controls button {{ border:1px solid rgba(246,240,223,.25); border-radius:5px; background:#f2efe4; color:#171714; padding:8px 10px; font:700 13px/1 var(--sans); cursor:pointer; }}
      .mav-controls input {{ flex:1 1 auto; min-width:160px; }}
      .mav-controls span {{ min-width:64px; text-align:right; }}
      body.mav-render-mode .mav-controls {{ display:none; }}
      .mav-v2-stage {{ position:absolute; inset:0; overflow:hidden; }}
      .mav-v2-thesis {{ position:absolute; left:96px; bottom:52px; width:900px; color:rgba(38,35,30,.46); font:600 20px/1.25 var(--sans); opacity:0; pointer-events:none; }}
      .mav-v2-headline {{ position:absolute; left:112px; top:84px; width:870px; height:180px; color:var(--ink); font-family:var(--serif); font-weight:800; line-height:.95; letter-spacing:0; z-index:8; }}
      .mav-v2-support {{ position:absolute; left:116px; top:282px; width:520px; color:var(--muted-ink); font:700 27px/1.08 var(--sans); text-transform:uppercase; z-index:8; }}
      .mav-v2-axis {{ position:absolute; left:190px; right:170px; top:606px; height:4px; background:rgba(31,30,26,.72); transform-origin:left center; transform:scaleX(.001); opacity:0; z-index:2; }}
      .mav-v2-connections {{ position:absolute; inset:0; z-index:3; pointer-events:none; overflow:visible; }}
      .mav-v2-connections path {{ fill:none; stroke:var(--teal); stroke-width:7; stroke-linecap:round; opacity:0; }}
      .mav-v2-object-layer {{ position:absolute; inset:0; z-index:5; }}
      .mav-v2-object.editorial-svg-wrap {{ position:absolute; opacity:0; filter:drop-shadow(0 20px 20px rgba(29,24,18,.13)); }}
      .mav-v2-object::after {{ content:attr(data-label); position:absolute; left:50%; top:calc(100% + 12px); transform:translateX(-50%); white-space:nowrap; color:var(--muted-ink); font:800 22px/1 var(--sans); text-transform:uppercase; opacity:.78; }}
      .mav-v2-scene .mav-slot-hero {{ left:1035px; top:260px; width:460px; height:460px; }}
      .mav-v2-scene .mav-slot-left {{ left:350px; top:455px; width:300px; height:300px; }}
      .mav-v2-scene .mav-slot-center {{ left:825px; top:400px; width:330px; height:330px; }}
      .mav-v2-scene .mav-slot-right {{ left:1305px; top:455px; width:300px; height:300px; }}
      .mav-v2-scene .mav-slot-top {{ left:900px; top:185px; width:230px; height:230px; }}
      .mav-v2-scene .mav-slot-bottom {{ left:1050px; top:690px; width:360px; height:220px; }}
      .mav-v2-annotation {{ position:absolute; left:870px; top:268px; z-index:9; padding:12px 18px; border:3px solid var(--ink); background:var(--paper-card); color:var(--ink); font:900 25px/1 var(--sans); text-transform:uppercase; transform:rotate(-2deg); opacity:0; }}
      .mav-v2-stamp {{ position:absolute; right:214px; top:230px; z-index:12; width:190px; height:92px; display:grid; place-items:center; border:7px solid var(--orange); color:var(--orange); font:1000 36px/1 var(--sans); text-transform:uppercase; transform:rotate(-12deg) scale(.6); opacity:0; }}
      .mav-v2-question {{ position:absolute; left:50%; top:49%; transform:translate(-50%,-50%) scale(.2); z-index:13; width:220px; height:220px; display:grid; place-items:center; border-radius:50%; background:var(--yellow); color:var(--ink); font:1000 170px/1 var(--serif); opacity:0; }}
      .mav-shell-document_stage .mav-v2-stage::before {{ content:""; position:absolute; left:650px; top:170px; width:620px; height:650px; background:var(--paper-card); border:14px solid #fff8e8; box-shadow:var(--soft-shadow); transform:rotate(-1.8deg); z-index:1; }}
      .mav-shell-network_stage .mav-v2-axis {{ top:674px; }}
      .mav-shell-full_frame_type_stage .mav-v2-headline {{ left:230px; top:240px; width:1420px; height:250px; text-align:center; font-size:110px; }}
    </style>
  </head>
  <body class="composition-body">
    <script>window.__EDITORIAL_SVG_BASE__ = "{project_prefix}/assets/editorial_svg/";</script>
    <div class="composition-root" data-duration="{duration}" data-scene-id="{html.escape(scene_id or "master")}">
      <div class="stage">
        {body}
        <div class="mav-flash"></div>
        <div class="debug-layer"><div class="safe-area"></div><div class="center-line-x"></div><div class="center-line-y"></div><div class="debug-readout"></div></div>
      </div>
      {audio}
    </div>
    {controls}
    <script src="{project_prefix}/vendor/gsap.min.js"></script>
    <script type="module">
      import {{ scaleToViewport, registerTimeline }} from "{project_prefix}/js/composition_runtime.js";
      import {{ hydrateEditorialSvgs }} from "{project_prefix}/js/svg_renderer.js";
      await hydrateEditorialSvgs(document);
      const root = document.querySelector(".composition-root");
      if (new URLSearchParams(location.search).get("render") === "1") document.body.classList.add("mav-render-mode");
      scaleToViewport(root);
      function fitText(el) {{
        el.classList.remove("mav-fit-failed");
        const min = Number(el.dataset.fontMin || 18);
        const max = Number(el.dataset.fontMax || 72);
        const maxLines = Number(el.dataset.maxLines || 3);
        function lineCount() {{
          const range = document.createRange();
          range.selectNodeContents(el);
          const tops = new Set(Array.from(range.getClientRects()).map((rect) => Math.round(rect.top)));
          range.detach();
          return Math.max(1, tops.size);
        }}
        let lo = min, hi = max, best = min;
        for (let i = 0; i < 9; i++) {{
          const mid = (lo + hi) / 2;
          el.style.fontSize = `${{mid}}px`;
          const lines = lineCount();
          const fits = el.scrollWidth <= el.clientWidth + 1 && lines <= maxLines;
          if (fits) {{ best = mid; lo = mid; }} else {{ hi = mid; }}
        }}
        el.style.fontSize = `${{best}}px`;
        const lines = lineCount();
        if (el.scrollWidth > el.clientWidth + 1 || lines > maxLines || best < min) el.classList.add("mav-fit-failed");
      }}
      await document.fonts.ready;
      document.querySelectorAll("[data-fit-text]").forEach(fitText);
      const tl = gsap.timeline({{ paused: true }});
      const scenes = Array.from(document.querySelectorAll(".mav-scene"));
      function actorElements(scene, id) {{
        if (!id) return [];
        return Array.from(scene.querySelectorAll(`[data-actor-id="${{CSS.escape(String(id))}}"], #${{CSS.escape(String(id))}}`));
      }}
      function actorElement(scene, id) {{
        return actorElements(scene, id)[0] || null;
      }}
      function actorCenter(scene, id) {{
        const stage = scene.querySelector(".mav-v2-stage");
        const el = actorElement(scene, id);
        if (!stage || !el) return null;
        const sr = stage.getBoundingClientRect();
        const er = el.getBoundingClientRect();
        const scaleX = 1920 / Math.max(1, sr.width);
        const scaleY = 1080 / Math.max(1, sr.height);
        return {{
          x: ((er.left + er.width / 2) - sr.left) * scaleX,
          y: ((er.top + er.height / 2) - sr.top) * scaleY
        }};
      }}
      function createConnection(scene, fromId, toId, bend = 0, key = "") {{
        const svg = scene.querySelector(".mav-v2-connections");
        const from = actorCenter(scene, fromId);
        const to = actorCenter(scene, toId);
        if (!svg || !from || !to) return null;
        const connectionKey = key || `${{fromId}}:${{toId}}`;
        const existing = svg.querySelector(`[data-connection-key="${{CSS.escape(connectionKey)}}"]`);
        if (existing) return existing;
        const dx = Math.max(120, Math.abs(to.x - from.x) * 0.45);
        const yBend = bend || (from.y <= to.y ? -70 : 70);
        const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
        path.setAttribute("d", `M ${{from.x.toFixed(1)}} ${{from.y.toFixed(1)}} C ${{(from.x + dx).toFixed(1)}} ${{(from.y + yBend).toFixed(1)}}, ${{(to.x - dx).toFixed(1)}} ${{(to.y + yBend).toFixed(1)}}, ${{to.x.toFixed(1)}} ${{to.y.toFixed(1)}}`);
        path.dataset.connection = `${{fromId}}:${{toId}}`;
        path.dataset.connectionKey = connectionKey;
        svg.appendChild(path);
        const length = path.getTotalLength();
        gsap.set(path, {{ strokeDasharray: length, strokeDashoffset: length, opacity: 0 }});
        return path;
      }}
      scenes.forEach((scene, index) => {{
        const start = Number(scene.dataset.start || 0);
        const dur = Number(scene.dataset.duration || {duration});
        tl.set(scene, {{ opacity: 1 }}, start);
        if (index > 0) tl.set(scenes[index - 1], {{ opacity: 0 }}, start);
        if (scene.classList.contains("mav-v2-scene")) {{
          tl.fromTo(scene.querySelectorAll(".mav-v2-headline,.mav-v2-support"), {{ opacity: 0, y: 34 }}, {{ opacity: 1, y: 0, stagger: 0.08, duration: 0.42, ease: "power3.out", immediateRender: false }}, start + 0.08);
          const needsAxis = scene.classList.contains("mav-shell-data_stage") || scene.classList.contains("mav-shell-timeline_stage") || scene.classList.contains("mav-shell-document_stage");
          if (needsAxis) tl.to(scene.querySelector(".mav-v2-axis"), {{ opacity: 1, scaleX: 1, duration: Math.min(1.1, Math.max(.45, dur * .22)), ease: "power3.inOut" }}, start + 0.16);
          let actions = [];
          try {{ actions = JSON.parse(scene.dataset.actions || "[]"); }} catch (err) {{}}
          actions.forEach((action, actionIndex) => {{
            const at = start + Number(action.at || 0);
            const target = String(action.target || action.to || action.from || "");
            const els = actorElements(scene, target);
            if (action.action === "reveal") tl.fromTo(els, {{ opacity: 0, y: 44, scale: .82, rotation: -4 }}, {{ opacity: 1, y: 0, scale: 1, rotation: 0, duration: .58, ease: "back.out(1.15)", immediateRender: false }}, at);
            else if (action.action === "count_to" || action.action === "replace_value") {{
              tl.to(els, {{ opacity: 1, scale: 1.08, duration: .34, ease: "power3.out" }}, at);
              tl.call(() => els.forEach((el) => el.dataset.label = action.text || action.to || action.value || el.dataset.label || ""), null, at + .12);
              tl.to(els, {{ scale: 1, duration: .38, ease: "power2.out" }}, at + .34);
            }} else if (action.action === "draw_connection" || action.action === "trace_path") {{
              tl.call(() => {{
                const from = action.from || action.target;
                const to = action.to || action.target;
                if (from === to) {{
                  const targetEls = actorElements(scene, to);
                  gsap.to(targetEls, {{ scale: 1.08, duration: .34, yoyo: true, repeat: 1, ease: "power2.inOut" }});
                  return;
                }}
                const path = createConnection(scene, from, to, actionIndex % 2 ? 80 : -80, `${{scene.dataset.sceneId}}-${{actionIndex}}-${{from}}-${{to}}`);
                if (path) gsap.to(path, {{ opacity: .92, strokeDashoffset: 0, duration: .82, ease: "power2.inOut" }});
              }}, null, at);
            }} else if (action.action === "compare_values") {{
              tl.to(els, {{ y: -72, scale: 1.16, duration: .62, ease: "power3.out" }}, at);
              tl.to(scene.querySelector(".mav-v2-annotation"), {{ opacity: 1, x: 0, textContent: action.text || "BEATEN", duration: .1 }}, at + .18);
            }} else if (action.action === "highlight" || action.action === "annotate" || action.action === "underline") {{
              const ann = scene.querySelector(".mav-v2-annotation");
              tl.call(() => {{ ann.textContent = action.text || "WATCH"; }}, null, at);
              tl.fromTo(ann, {{ opacity: 0, y: 18, scale: .9 }}, {{ opacity: 1, y: 0, scale: 1, duration: .36, ease: "back.out(1.2)", immediateRender: false }}, at);
            }} else if (action.action === "stamp" || action.action === "interrupt" || action.action === "paper_cover") {{
              const stamp = scene.querySelector(".mav-v2-stamp");
              tl.call(() => {{ stamp.textContent = action.text || "RISK"; }}, null, at);
              tl.fromTo(stamp, {{ opacity: 0, scale: 1.7, rotation: -20 }}, {{ opacity: 1, scale: 1, rotation: -12, duration: .28, ease: "back.out(1.8)", immediateRender: false }}, at);
              tl.to(scene.querySelector(".camera"), {{ x: -10, yoyo: true, repeat: 1, duration: .06 }}, at + .1);
            }} else if (action.action === "compress") {{
              tl.to(els, {{ scaleX: .62, scaleY: 1.08, duration: .58, ease: "power3.inOut" }}, at);
            }} else if (action.action === "expand" || action.action === "scale") {{
              tl.to(els, {{ scale: Number(action.to || 1.22), duration: .58, ease: "power3.out" }}, at);
            }} else if (action.action === "transform_role" || action.action === "carry_to_next_scene") {{
              tl.to(els, {{ x: 80, y: -26, scale: .74, duration: .72, ease: "power3.inOut" }}, at);
            }} else if (action.action === "collapse") {{
              tl.to(scene.querySelectorAll(".mav-v2-object"), {{ x: 0, y: 0, scale: .18, opacity: .25, duration: .62, ease: "power3.inOut" }}, at);
              tl.to(scene.querySelector(".mav-v2-question"), {{ opacity: 1, scale: 1, duration: .56, ease: "back.out(1.3)" }}, at + .15);
            }}
          }});
          tl.to(scene.querySelector(".camera"), {{ scale: 1.018, duration: Math.max(0.5, dur - 0.2), ease: "none" }}, start);
        }} else {{
          tl.fromTo(scene.querySelectorAll(".mav-text"), {{ opacity: 0, y: 42 }}, {{ opacity: 1, y: 0, stagger: 0.14, duration: 0.45, ease: "power3.out", immediateRender: false }}, start + 0.12);
          tl.fromTo(scene.querySelectorAll(".editorial-svg-wrap"), {{ opacity: 0, y: -38, scale: 0.94, rotation: -3 }}, {{ opacity: 1, y: 0, scale: 1, rotation: 0, stagger: 0.12, duration: 0.56, ease: "back.out(1.1)", immediateRender: false }}, start + 0.22);
          tl.to(scene.querySelector(".camera"), {{ scale: 1.025, duration: Math.max(0.5, dur - 0.2), ease: "none" }}, start);
        }}
        if (index < scenes.length - 1) tl.fromTo(".mav-flash", {{ opacity: 0 }}, {{ opacity: 0.42, duration: 0.04, yoyo: true, repeat: 1 }}, start + dur - 0.16);
      }});
      tl.set({{}}, {{}}, {duration});
      registerTimeline("{html.escape(scene_id or "mav_master")}", tl, {duration});
      tl.pause().time(Math.min(0.75, {duration} - 0.1));
      const audio = document.querySelector("#mav-audio");
      const play = document.querySelector("#mav-play");
      const pause = document.querySelector("#mav-pause");
      const restart = document.querySelector("#mav-restart");
      const seek = document.querySelector("#mav-seek");
      const time = document.querySelector("#mav-time");
      const mute = document.querySelector("#mav-mute");
      let syncing = false;
      function syncUi() {{
        if (!seek || !time) return;
        seek.value = String(tl.time());
        time.textContent = `${{tl.time().toFixed(2)}}s`;
      }}
      function seekTo(value) {{
        const next = Math.max(0, Math.min({duration}, Number(value) || 0));
        tl.time(next);
        if (audio) audio.currentTime = next;
        syncUi();
      }}
      play?.addEventListener("click", async () => {{
        if (tl.time() >= {duration} - 0.05) seekTo(0);
        if (audio) {{
          audio.currentTime = tl.time();
          try {{ await audio.play(); }} catch (err) {{ /* Browser may block until gesture settles. */ }}
        }}
        tl.play();
      }});
      pause?.addEventListener("click", () => {{
        tl.pause();
        audio?.pause();
        syncUi();
      }});
      restart?.addEventListener("click", async () => {{
        seekTo(0);
        if (audio) {{
          try {{ await audio.play(); }} catch (err) {{}}
        }}
        tl.play(0);
      }});
      seek?.addEventListener("input", () => {{
        tl.pause();
        audio?.pause();
        seekTo(seek.value);
      }});
      mute?.addEventListener("click", () => {{
        if (!audio) return;
        audio.muted = !audio.muted;
        mute.textContent = audio.muted ? "Unmute" : "Mute";
      }});
      audio?.addEventListener("timeupdate", () => {{
        if (syncing || audio.paused) return;
        syncing = true;
        if (Math.abs(tl.time() - audio.currentTime) > 0.08) tl.time(audio.currentTime);
        syncUi();
        syncing = false;
      }});
      tl.eventCallback("onUpdate", syncUi);
      tl.eventCallback("onComplete", () => audio?.pause());
      if (new URLSearchParams(location.search).get("autoplay") === "1") {{
        seekTo(0);
        audio?.pause();
        tl.play(0);
      }}
      syncUi();
      window.__templateLabReady = true;
      window.__mavQaReport = () => {{
        const violations = [];
        document.querySelectorAll("[data-qa-required]").forEach((el) => {{
          const r = el.getBoundingClientRect();
          if (r.width <= 0 || r.height <= 0) violations.push({{ code:"ZERO_SIZE", role: el.dataset.qaRole || "" }});
          if (el.classList.contains("mav-fit-failed")) violations.push({{ code:"TEXT_FIT_FAILED", role: el.dataset.qaRole || "" }});
        }});
        return {{ status: violations.length ? "failed" : "passed", violations }};
      }};
    </script>
  </body>
</html>
"""


def build_preview_v2(run_path: Path) -> dict[str, Any]:
    narration = read_json(run_path / "narration.json")
    timing = read_json(run_path / "audio_timing.json")
    plan = read_json(run_path / "scene_plan_v2.json")
    composition_dir = run_path / "compositions"
    scene_dir = composition_dir / "scenes_v2"
    scene_dir.mkdir(parents=True, exist_ok=True)
    master_body = "\n".join(_v2_scene_html(scene) for scene in plan["scenes"])
    master_html = _html_document(
        title=f"{plan['title']} MAV Preview V2",
        body=master_body,
        project_prefix="../../../project",
        duration=float(plan["duration"]),
        audio_src="../voiceover.mp3",
    )
    master_path = composition_dir / "master_v2.html"
    master_path.write_text(master_html, encoding="utf-8")
    scenes_payload = []
    for scene in plan["scenes"]:
        scene_html = _html_document(
            title=f"{scene['id']} MAV Preview V2",
            body=_v2_scene_html(scene, isolated=True).replace(f'data-start="{scene["start"]}"', 'data-start="0"'),
            project_prefix="../../../../project",
            duration=float(scene["duration"]),
            scene_id=scene["id"],
            audio_src=None,
        )
        scene_path = scene_dir / f"{scene['id']}.html"
        scene_path.write_text(scene_html, encoding="utf-8")
        scenes_payload.append({
            "id": scene["id"],
            "path": str(scene_path.relative_to(run_path)),
            "start": scene["start"],
            "duration": scene["duration"],
            "scene_shell": scene["scene_shell"],
            "layout_variant": scene["layout_variant"],
            "motion_grammar": scene["motion_grammar"],
            "narration_ids": scene["narration_ids"],
            "display_text": scene["display_text"],
            "objects": scene["objects"],
            "actions": scene["actions"],
        })
    manifest = {
        "run_id": plan["run_id"],
        "title": plan["title"],
        "duration": plan["duration"],
        "scene_count": len(plan["scenes"]),
        "master": "compositions/master_v2.html",
        "audio": "voiceover.mp3",
        "scenes": scenes_payload,
        "hashes": {
            "scene_plan": sha256_file(run_path / "scene_plan_v2.json"),
            "master_composition": sha256_text(master_html),
            "audio": sha256_file(run_path / "voiceover.mp3") if (run_path / "voiceover.mp3").exists() else "",
            "dependencies": dependency_hashes(),
        },
        "validation": {
            "plan": "validation/plan_validation_v2.json",
            "layout": "validation/layout_validation_v2.json",
            "presentation_risk": "validation/presentation_risk.json",
        },
        "narration_paragraphs": narration["paragraphs"],
        "audio_timing": timing,
    }
    write_json(run_path / "preview_manifest_v2.json", manifest)
    return manifest


def main() -> None:
    from mav_schema import run_dir

    parser = argparse.ArgumentParser(description="Build MAV v2 HTML previews locally without calling APIs.")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--v2", action="store_true", help="Accepted for compatibility; v2 is the only supported preview mode.")
    args = parser.parse_args()
    manifest = build_preview_v2(run_dir(args.run_id))
    print(f"Preview built: {manifest['master']}")


if __name__ == "__main__":
    main()
