import { getSvgAsset, loadSvgManifest, validateSelection } from "./svg_registry.js";
import { assertPlannerPayloadSafe } from "./svg_validation.js";

const svgCache = new Map();

function svgBasePath() {
  return window.__EDITORIAL_SVG_BASE__ || "../assets/editorial_svg/";
}

function classToken(value) {
  return String(value || "").replace(/[^a-zA-Z0-9_-]/g, "_");
}

async function fetchSvg(asset) {
  if (!svgCache.has(asset.file)) {
    svgCache.set(asset.file, fetch(`${svgBasePath()}${asset.file}`).then((res) => {
      if (!res.ok) throw new Error(`Unable to load ${asset.file}`);
      return res.text();
    }));
  }
  return svgCache.get(asset.file);
}

export async function renderEditorialSvg(options) {
  assertPlannerPayloadSafe(options);
  const { id, variant = "default", palette = "ink", className = "", ariaLabel = "" } = options;
  const { manifest, asset } = await getSvgAsset(id);
  validateSelection({ manifest, asset, variant, palette, animation: options.animation });
  const markup = await fetchSvg(asset);
  if (/<image\b|base64|(?:href|src)\s*=\s*["'](?:https?:)?\/\//i.test(markup)) {
    throw new Error(`${asset.id} contains a forbidden external or raster reference`);
  }
  const wrapper = document.createElement("div");
  wrapper.className = `editorial-svg-wrap palette-${classToken(palette)} variant-${classToken(variant)} ${className}`.trim();
  wrapper.dataset.svgId = id;
  wrapper.dataset.variant = variant;
  wrapper.dataset.palette = palette;
  wrapper.innerHTML = markup;
  const svg = wrapper.querySelector("svg");
  if (!svg) throw new Error(`${asset.id} did not produce an SVG root`);
  svg.setAttribute("aria-label", ariaLabel || asset.title);
  svg.setAttribute("data-svg-id", id);
  for (const part of asset.parts) {
    if (!svg.querySelector(`[data-part="${part}"]`)) throw new Error(`${asset.id} is missing semantic part ${part}`);
  }
  return wrapper;
}

export async function hydrateEditorialSvgs(root = document) {
  const hosts = Array.from(root.querySelectorAll("[data-editorial-svg]"));
  for (const host of hosts) {
    const node = await renderEditorialSvg({
      id: host.dataset.editorialSvg,
      variant: host.dataset.variant || "default",
      palette: host.dataset.palette || "ink",
      className: `${host.className || ""} ${host.dataset.svgClass || ""}`.trim(),
      ariaLabel: host.dataset.ariaLabel || ""
    });
    if (host.id) node.id = host.id;
    for (const attr of host.attributes) {
      if (attr.name === "id" || attr.name === "class") continue;
      if (attr.name.startsWith("data-") || attr.name.startsWith("aria-") || attr.name === "role") {
        node.setAttribute(attr.name, attr.value);
      }
    }
    host.replaceWith(node);
  }
}

export async function allAssets() {
  const manifest = await loadSvgManifest();
  return manifest.assets;
}
