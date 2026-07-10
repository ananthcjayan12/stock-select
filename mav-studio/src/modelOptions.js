export const LLM_TASKS = [
  {
    key: "script_structure",
    label: "Script outline",
    providers: {
      gemini: ["gemini-3.1-flash-lite", "gemini-3.5-flash"],
      anthropic: ["claude-sonnet-5", "claude-opus-4-8"]
    }
  },
  {
    key: "script_writing",
    label: "Script writing",
    providers: {
      gemini: ["gemini-3.1-flash-lite", "gemini-3.5-flash"],
      anthropic: ["claude-opus-4-8", "claude-sonnet-5"]
    }
  },
  {
    key: "v3_creative_director",
    label: "V3 director",
    providers: {
      zai: ["glm-5.2"],
      anthropic: ["claude-opus-4-8"]
    }
  },
  {
    key: "v3_scene_coder",
    label: "V3 coder",
    providers: {
      moonshot: ["kimi-k2.7-code"],
      gemini: ["gemini-3.5-flash"],
      anthropic: ["claude-sonnet-5"]
    }
  },
  {
    key: "v3_beat_patch",
    label: "V3 beat patch",
    providers: {
      moonshot: ["kimi-k2.7-code"],
      zai: ["glm-5.2"]
    }
  },
  {
    key: "v3_scene_designer",
    label: "V3 legacy scene",
    providers: {
      zai: ["glm-5.2"],
      gemini: ["gemini-3.5-flash"],
      anthropic: ["claude-opus-4-8"]
    }
  },
  {
    key: "plan_repair",
    label: "Plan repair",
    providers: {
      gemini: ["gemini-3.1-flash-lite", "gemini-3.5-flash"],
      anthropic: ["claude-sonnet-5"]
    }
  }
];

export const DEFAULT_LLM_MAP = Object.fromEntries(
  LLM_TASKS.map((task) => {
    const provider = Object.keys(task.providers)[0];
    return [task.key, { provider, model: task.providers[provider][0] }];
  })
);

export function normalizeLlmMap(llmMap = {}) {
  const normalized = {};
  for (const task of LLM_TASKS) {
    const current = llmMap[task.key] || {};
    const provider = task.providers[current.provider] ? current.provider : Object.keys(task.providers)[0];
    const models = task.providers[provider];
    const model = models.includes(current.model) ? current.model : models[0];
    normalized[task.key] = { provider, model };
  }
  return normalized;
}
