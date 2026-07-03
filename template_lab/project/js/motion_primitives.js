function q(target) {
  return typeof target === "string" ? document.querySelector(target) : target;
}

function qa(target) {
  return typeof target === "string" ? Array.from(document.querySelectorAll(target)) : Array.from(target || []);
}

export function buildTextLines(tl, elements, start, options = {}) {
  const lines = qa(elements);
  const stagger = options.stagger ?? 0.28;
  const duration = options.duration ?? 0.48;
  lines.forEach((line, index) => {
    tl.fromTo(line, { opacity: 0, y: 44 }, { opacity: 1, y: 0, duration, ease: "power3.out" }, start + index * stagger);
  });
}

export function drawUnderline(tl, element, start, options = {}) {
  tl.fromTo(q(element), { scaleX: 0, opacity: 1 }, { scaleX: 1, duration: options.duration ?? 0.42, ease: "power2.out" }, start);
}

export function drawDashedFrame(tl, svg, start, options = {}) {
  const paths = qa(q(svg).querySelectorAll("path"));
  paths.forEach((path, index) => {
    const length = path.getTotalLength();
    const dashPattern = path.getAttribute("stroke-dasharray") || "22 15";
    tl.set(path, { strokeDasharray: `${length}`, strokeDashoffset: length, opacity: 1 }, start);
    tl.to(path, { strokeDashoffset: 0, duration: options.duration ?? 0.42, ease: "power2.out" }, start + index * (options.stagger ?? 0.12));
    tl.set(path, { strokeDasharray: dashPattern, strokeDashoffset: 0 }, start + index * (options.stagger ?? 0.12) + (options.duration ?? 0.42));
  });
}

export function paperDrop(tl, element, start, options = {}) {
  const el = q(element);
  tl.fromTo(
    el,
    { opacity: 0, y: options.fromY ?? -84, x: options.fromX ?? 0, rotation: (options.rotation ?? 0) - 5, scale: options.fromScale ?? 0.96 },
    { opacity: 1, y: 0, x: 0, rotation: options.rotation ?? 0, scale: 1, duration: options.duration ?? 0.62, ease: options.ease ?? "back.out(1.15)" },
    start
  );
}

export function drawArrow(tl, svg, start, options = {}) {
  const root = q(svg);
  const path = root.querySelector(".arrow-path");
  const head = root.querySelector(".arrow-head");
  const length = path.getTotalLength();
  tl.set(path, { strokeDasharray: `${length}`, strokeDashoffset: length, opacity: 1 }, start);
  tl.set(head, { opacity: 0, scale: 0.7, transformOrigin: "center center" }, start);
  tl.to(path, { strokeDashoffset: 0, duration: options.duration ?? 0.52, ease: "power2.out" }, start);
  tl.to(head, { opacity: 1, scale: 1, duration: 0.16, ease: "power2.out" }, start + (options.duration ?? 0.52) - 0.08);
}

export function highlightSweep(tl, element, start, options = {}) {
  tl.fromTo(q(element), { scaleX: 0, opacity: 0.92 }, { scaleX: 1, opacity: options.opacity ?? 0.92, duration: options.duration ?? 0.58, ease: "power2.out" }, start);
}

export function drawConnectionLine(tl, element, start, options = {}) {
  const line = q(element);
  const length = line.getTotalLength();
  tl.set(line, { strokeDasharray: `${length}`, strokeDashoffset: length, opacity: 1 }, start);
  tl.to(line, { strokeDashoffset: 0, duration: options.duration ?? 0.46, ease: "power2.out" }, start);
}

export function slowCameraPush(tl, element, start, options = {}) {
  tl.fromTo(
    q(element),
    { scale: options.fromScale ?? 1, x: options.fromX ?? 0, y: options.fromY ?? 0 },
    { scale: options.toScale ?? 1.035, x: options.toX ?? 0, y: options.toY ?? 0, duration: options.duration ?? 5, ease: "none" },
    start
  );
}

export function slowCardDrift(tl, element, start, options = {}) {
  tl.to(q(element), { x: options.x ?? 8, y: options.y ?? -7, rotation: options.rotation ?? "+=0.8", duration: options.duration ?? 3, ease: "sine.inOut" }, start);
}

export function paperWipeTransition(tl, element, start, options = {}) {
  const el = q(element);
  const distance = options.distance ?? 1188;
  const fromY = options.from === "bottom" ? distance : -distance;
  const toY = options.to === "top" ? -distance : distance;
  tl.set(el, { y: fromY, opacity: 1 }, start);
  tl.to(el, { y: 0, duration: options.inDuration ?? 0.34, ease: "power3.inOut" }, start);
  tl.to(el, { y: toY, duration: options.outDuration ?? 0.36, ease: "power3.inOut" }, start + (options.hold ?? 0.12) + (options.inDuration ?? 0.34));
}

export function editorialHardCut(tl, element, start, options = {}) {
  tl.set(q(element), { opacity: options.opacity ?? 0.35 }, start);
  tl.to(q(element), { opacity: 0, duration: options.duration ?? 0.06, ease: "none" }, start + 0.03);
}

export function grainOverlay(tl, element, start, options = {}) {
  const el = q(element);
  tl.set(el, { opacity: options.opacity ?? 0.22 }, start);
}
