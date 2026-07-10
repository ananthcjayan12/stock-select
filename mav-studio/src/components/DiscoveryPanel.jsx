import { Check, Loader2, Mic2, Play, Plus, Save, Search, SlidersHorizontal } from "lucide-react";
import { LLM_TASKS } from "../modelOptions";

const GEMINI_TTS_VOICES = ["Kore", "Puck", "Charon", "Zephyr", "Fenrir", "Leda", "Orus", "Aoede"];

function formatDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function DiscoveryPanel({
  template,
  suggestions,
  loading,
  selectedSuggestionId,
  topic,
  customAngle,
  settings,
  busy,
  activeRun,
  onRefresh,
  onSelectSuggestion,
  onTopicChange,
  onAngleChange,
  onSettingsChange,
  onSaveSettings,
  onCreateRun,
  onCreateAndRun
}) {
  const updateSetting = (patch) => {
    onSettingsChange({ ...settings, ...patch });
  };

  const updateLlmTask = (task, patch) => {
    onSettingsChange({
      ...settings,
      llmMap: {
        ...(settings.llmMap || {}),
        [task]: {
          ...((settings.llmMap || {})[task] || {}),
          ...patch
        }
      }
    });
  };

  const changeTaskProvider = (task, provider, models) => {
    updateLlmTask(task, { provider, model: models[0] });
  };

  return (
    <section className="section-block discovery-layout">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Discovery</p>
          <h2>{template ? template.name : "No template selected"}</h2>
        </div>
        <button className="icon-button" type="button" onClick={onRefresh} disabled={!template || loading} title="Refresh suggestions">
          {loading ? <Loader2 size={17} className="spin" /> : <Search size={17} />}
        </button>
      </div>

      <div className="suggestion-list">
        {suggestions.map((suggestion) => (
          <article
            key={suggestion.id}
            className={`suggestion-card ${selectedSuggestionId === suggestion.id ? "is-selected" : ""}`}
          >
            <div className="suggestion-copy">
              <strong>{suggestion.title}</strong>
              <span>{suggestion.source}{suggestion.published_at ? ` / ${formatDate(suggestion.published_at)}` : ""}</span>
            </div>
            <button
              className="text-button"
              type="button"
              onClick={() => onSelectSuggestion(suggestion)}
              title="Select topic"
            >
              <Check size={16} />
              Select
            </button>
          </article>
        ))}
      </div>

      <div className="input-grid">
        <label>
          <span>Topic</span>
          <input value={topic} onChange={(event) => onTopicChange(event.target.value)} placeholder="Custom topic" />
        </label>
        <label>
          <span>Angle</span>
          <textarea value={customAngle} onChange={(event) => onAngleChange(event.target.value)} placeholder="Optional editorial angle" />
        </label>
      </div>

      <div className="settings-row">
        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={settings.confirmPaidApi}
            onChange={(event) => updateSetting({ confirmPaidApi: event.target.checked })}
          />
          <span>Confirm paid APIs</span>
        </label>
        <label>
          <span>Duration</span>
          <input
            className="number-input"
            type="number"
            min="30"
            max="120"
            value={settings.duration}
            onChange={(event) => updateSetting({ duration: Number(event.target.value) })}
          />
        </label>
      </div>

      <div className="advanced-settings">
        <div className="settings-subhead">
          <Mic2 size={15} />
          <strong>Voice</strong>
        </div>
        <div className="settings-grid">
          <label>
            <span>Audio provider</span>
            <select value={settings.audioProvider} onChange={(event) => updateSetting({ audioProvider: event.target.value })}>
              <option value="gemini">Gemini TTS</option>
              <option value="elevenlabs">ElevenLabs</option>
            </select>
          </label>
          <label>
            <span>Gemini voice</span>
            <select value={settings.geminiTtsVoice || "Kore"} onChange={(event) => updateSetting({ geminiTtsVoice: event.target.value })}>
              {GEMINI_TTS_VOICES.map((voice) => (
                <option value={voice} key={voice}>{voice}</option>
              ))}
            </select>
          </label>
          <label>
            <span>ElevenLabs voice ID</span>
            <input
              value={settings.elevenLabsVoiceId || ""}
              onChange={(event) => updateSetting({ elevenLabsVoiceId: event.target.value })}
              placeholder="Voice ID"
            />
          </label>
        </div>
      </div>

      <div className="advanced-settings">
        <div className="settings-subhead">
          <SlidersHorizontal size={15} />
          <strong>LLM mapping</strong>
          <button
            className="text-button settings-save-button"
            type="button"
            onClick={onSaveSettings}
            disabled={busy}
            title={activeRun ? "Save settings to this run and local defaults" : "Save local defaults"}
          >
            <Save size={14} />
            Save
          </button>
        </div>
        <div className="model-map">
          {LLM_TASKS.map((task) => {
            const current = (settings.llmMap || {})[task.key] || {};
            const provider = current.provider || Object.keys(task.providers)[0];
            const models = task.providers[provider] || task.providers[Object.keys(task.providers)[0]];
            const model = models.includes(current.model) ? current.model : models[0];
            return (
              <div className="model-map-row" key={task.key}>
                <span>{task.label}</span>
                <select
                  value={provider}
                  onChange={(event) => changeTaskProvider(task.key, event.target.value, task.providers[event.target.value] || [])}
                >
                  {Object.entries(task.providers).map(([providerKey]) => (
                    <option value={providerKey} key={providerKey}>{providerKey}</option>
                  ))}
                </select>
                <select value={model} onChange={(event) => updateLlmTask(task.key, { provider, model: event.target.value })}>
                  {models.map((modelName) => (
                    <option value={modelName} key={modelName}>{modelName}</option>
                  ))}
                </select>
              </div>
            );
          })}
        </div>
        <label className="compact-number">
          <span>Scene concurrency</span>
          <input
            className="number-input"
            type="number"
            min="1"
            max="12"
            value={settings.v3SceneConcurrency || 4}
            onChange={(event) => updateSetting({ v3SceneConcurrency: Number(event.target.value) })}
          />
        </label>
      </div>

      <div className="action-row">
        <button className="secondary-button" type="button" onClick={onCreateRun} disabled={!template || !topic.trim() || busy}>
          <Plus size={16} />
          Create run
        </button>
        <button
          className="primary-button"
          type="button"
          onClick={onCreateAndRun}
          disabled={!template || !topic.trim() || busy || !settings.confirmPaidApi}
          title="Create and execute"
        >
          {busy ? <Loader2 size={16} className="spin" /> : <Play size={16} />}
          Create + run
        </button>
      </div>
    </section>
  );
}
