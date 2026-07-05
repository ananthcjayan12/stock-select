export const FORBIDDEN_PLANNER_KEYS = new Set(["svg", "svg_markup", "path", "path_data", "raw_html", "raw_css", "javascript"]);

export function assertPlannerPayloadSafe(payload) {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    throw new Error("Planner payload must be an object");
  }
  for (const key of Object.keys(payload)) {
    if (FORBIDDEN_PLANNER_KEYS.has(key)) {
      throw new Error(`Forbidden planner key: ${key}`);
    }
  }
  return true;
}

export function assertNoRemotePath(value) {
  if (typeof value === "string" && /^(https?:)?\/\//.test(value)) {
    throw new Error(`Remote references are not allowed: ${value}`);
  }
}
