import { assertNoRemotePath } from "./svg_validation.js";

let manifestPromise;

function svgBasePath() {
  return window.__EDITORIAL_SVG_BASE__ || "../assets/editorial_svg/";
}

export async function loadSvgManifest() {
  if (!manifestPromise) {
    manifestPromise = fetch(`${svgBasePath()}manifest.json`).then((res) => {
      if (!res.ok) throw new Error(`Unable to load SVG manifest: ${res.status}`);
      return res.json();
    });
  }
  return manifestPromise;
}

export async function getSvgAsset(id) {
  const manifest = await loadSvgManifest();
  const asset = manifest.assets.find((item) => item.id === id);
  if (!asset) throw new Error(`Unknown editorial SVG asset: ${id}`);
  assertNoRemotePath(asset.file);
  return { manifest, asset };
}

export function validateSelection({ manifest, asset, variant = "default", palette = "ink", animation = null }) {
  if (!asset.variants.includes(variant)) {
    throw new Error(`${asset.id} does not support variant ${variant}`);
  }
  if (!asset.palettes.includes(palette)) {
    throw new Error(`${asset.id} does not support palette ${palette}`);
  }
  if (animation && !asset.animation_presets.includes(animation)) {
    throw new Error(`${asset.id} does not support animation ${animation}`);
  }
  if (!manifest.approved_variants.includes(variant)) throw new Error(`Unapproved variant: ${variant}`);
  if (!manifest.approved_palettes.includes(palette)) throw new Error(`Unapproved palette: ${palette}`);
  if (animation && !manifest.approved_animation_presets.includes(animation)) throw new Error(`Unapproved animation: ${animation}`);
}
