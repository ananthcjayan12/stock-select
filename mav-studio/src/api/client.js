export const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {})
    },
    ...options
  });

  if (!response.ok) {
    let detail = response.statusText;
    try {
      const payload = await response.json();
      detail = payload.detail || detail;
    } catch {
      // Keep the HTTP status text.
    }
    throw new Error(detail);
  }

  return response.json();
}

export function assetUrl(path) {
  if (!path) return "";
  if (path.startsWith("http")) return path;
  return `${API_BASE}${path}`;
}

export const api = {
  async templates() {
    return request("/api/templates");
  },
  async discover(themeId) {
    return request(`/api/discover/${themeId}?limit=10`);
  },
  async research(themeId, topic, customAngle) {
    return request(`/api/discover/${themeId}/research`, {
      method: "POST",
      body: JSON.stringify({ topic, custom_angle: customAngle })
    });
  },
  async runs() {
    return request("/api/runs");
  },
  async createRun(payload) {
    return request("/api/runs", {
      method: "POST",
      body: JSON.stringify(payload)
    });
  },
  async getRun(runId) {
    return request(`/api/runs/${runId}`);
  },
  async executeRun(runId, payload) {
    return request(`/api/runs/${runId}/execute`, {
      method: "POST",
      body: JSON.stringify(payload)
    });
  },
  async stopRun(runId) {
    return request(`/api/runs/${runId}/stop`, {
      method: "POST"
    });
  },
  async deleteRun(runId) {
    return request(`/api/runs/${runId}`, {
      method: "DELETE"
    });
  },
  async saveRunSettings(runId, settings) {
    return request(`/api/runs/${runId}/settings`, {
      method: "PUT",
      body: JSON.stringify({ settings })
    });
  },
  async regenerateScene(runId, sceneId, payload) {
    return request(`/api/runs/${runId}/scenes/${sceneId}/regenerate`, {
      method: "POST",
      body: JSON.stringify(payload)
    });
  },
  async renderRun(runId, payload) {
    return request(`/api/runs/${runId}/render`, {
      method: "POST",
      body: JSON.stringify(payload)
    });
  }
};
