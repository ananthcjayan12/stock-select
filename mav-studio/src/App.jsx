import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, Clapperboard, RefreshCw } from "lucide-react";
import { api } from "./api/client";
import { DiscoveryPanel } from "./components/DiscoveryPanel";
import { PipelinePanel } from "./components/PipelinePanel";
import { RunTable } from "./components/RunTable";
import { TemplateGrid } from "./components/TemplateGrid";
import { usePipelineStream } from "./hooks/usePipelineStream";
import { DEFAULT_LLM_MAP, normalizeLlmMap } from "./modelOptions";

const DEFAULT_SETTINGS = {
  confirmPaidApi: false,
  duration: 60,
  modelProvider: "gemini",
  audioProvider: "gemini",
  geminiTtsVoice: "Kore",
  geminiTtsModel: "gemini-3.1-flash-tts-preview",
  elevenLabsVoiceId: "",
  elevenLabsModel: "eleven_v3",
  v3SceneConcurrency: 4,
  llmMap: DEFAULT_LLM_MAP
};

function mergeSettings(settings = {}) {
  return {
    ...DEFAULT_SETTINGS,
    ...settings,
    llmMap: {
      ...DEFAULT_SETTINGS.llmMap,
      ...normalizeLlmMap(settings.llmMap || {})
    }
  };
}

function loadSavedSettings() {
  try {
    const raw = window.localStorage.getItem("mavStudioSettings");
    return raw ? mergeSettings(JSON.parse(raw)) : DEFAULT_SETTINGS;
  } catch {
    return DEFAULT_SETTINGS;
  }
}

export default function App() {
  const [templates, setTemplates] = useState([]);
  const [runs, setRuns] = useState([]);
  const [selectedTemplate, setSelectedTemplate] = useState(null);
  const [suggestions, setSuggestions] = useState([]);
  const [selectedSuggestionId, setSelectedSuggestionId] = useState("");
  const [topic, setTopic] = useState("");
  const [customAngle, setCustomAngle] = useState("");
  const [settings, setSettings] = useState(loadSavedSettings);
  const [activeRun, setActiveRun] = useState(null);
  const [logs, setLogs] = useState([]);
  const [streamToken, setStreamToken] = useState(0);
  const [loadingDiscovery, setLoadingDiscovery] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const activeRunId = activeRun?.id;

  const refreshRuns = useCallback(async () => {
    const payload = await api.runs();
    setRuns(payload.runs || []);
  }, []);

  const refreshActiveRun = useCallback(async () => {
    if (!activeRunId) return;
    const payload = await api.getRun(activeRunId);
    setActiveRun(payload.run);
    await refreshRuns();
  }, [activeRunId, refreshRuns]);

  const loadDiscovery = useCallback(async (template) => {
    if (!template) return;
    setLoadingDiscovery(true);
    setError("");
    try {
      const payload = await api.discover(template.id);
      setSuggestions(payload.suggestions || []);
    } catch (err) {
      setError(err.message);
      setSuggestions([]);
    } finally {
      setLoadingDiscovery(false);
    }
  }, []);

  useEffect(() => {
    async function boot() {
      try {
        const [templatePayload, runPayload] = await Promise.all([api.templates(), api.runs()]);
        const loadedTemplates = templatePayload.templates || [];
        setTemplates(loadedTemplates);
        setRuns(runPayload.runs || []);
        if (loadedTemplates[0]) {
          setSelectedTemplate(loadedTemplates[0]);
          setSettings((current) => ({ ...current, duration: loadedTemplates[0].default_duration || 60 }));
          loadDiscovery(loadedTemplates[0]);
        }
      } catch (err) {
        setError(err.message);
      }
    }
    boot();
  }, [loadDiscovery]);

  const handleStreamEvent = useCallback((event) => {
    if (event.type === "log" && event.line) {
      setLogs((current) => [...current, event.line].slice(-160));
    }
    if (event.type === "status" && event.run) {
      setActiveRun(event.run);
      setRuns((current) => {
        const next = current.filter((run) => run.id !== event.run.id);
        return [event.run, ...next];
      });
    }
  }, []);

  const restartRunStream = useCallback(() => {
    setStreamToken((current) => current + 1);
  }, []);

  usePipelineStream(activeRunId, handleStreamEvent, streamToken);

  useEffect(() => {
    if (!activeRun?.id) return;
    setSettings(mergeSettings(activeRun.settings || {}));
  }, [activeRun?.id]);

  const selectTemplate = (template) => {
    setSelectedTemplate(template);
    setSettings((current) => ({ ...current, duration: template.default_duration || current.duration }));
    setSelectedSuggestionId("");
    setTopic("");
    setCustomAngle("");
    loadDiscovery(template);
  };

  const selectSuggestion = (suggestion) => {
    setSelectedSuggestionId(suggestion.id);
    setTopic(suggestion.title);
    setCustomAngle(suggestion.summary || "");
  };

  const createRun = async ({ execute = false } = {}) => {
    if (!selectedTemplate || !topic.trim()) return;
    setBusy(true);
    setError("");
    try {
      const requestSettings = mergeSettings(settings);
      let facts = [];
      if (requestSettings.confirmPaidApi) {
        const research = await api.research(selectedTemplate.id, topic.trim(), customAngle.trim());
        facts = research.facts || [];
      }
      const created = await api.createRun({
        template_id: selectedTemplate.id,
        topic: topic.trim(),
        custom_angle: customAngle.trim(),
        settings: {
          ...requestSettings,
          tone: selectedTemplate.default_tone
        },
        facts
      });
      let run = created.run;
      if (execute) {
        setLogs(["Submitting full pipeline run..."]);
        const executed = await api.executeRun(run.id, {
          from_step: 1,
          stop_after_step: 8,
          confirm_paid_api: requestSettings.confirmPaidApi,
          force_paid_api: false
        });
        run = executed.run;
        restartRunStream();
      }
      setActiveRun(run);
      if (!execute) setLogs([]);
      await refreshRuns();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const runIsActive = activeRun?.status === "running" || activeRun?.status === "rendering";

  const executeActiveRun = async ({
    fromStep,
    stopAfterStep,
    targetSceneId = null,
    customInstruction = "",
    forcePaidApi = false
  }) => {
    if (!activeRun || runIsActive) return;
    setBusy(true);
    setError("");
    setLogs([
      `${targetSceneId ? `Regenerating ${targetSceneId}` : `Running step ${fromStep}`}${
        stopAfterStep > fromStep ? ` through step ${stopAfterStep}` : ""
      }...`
    ]);
    try {
      const payload = await api.executeRun(activeRun.id, {
        from_step: fromStep,
        stop_after_step: stopAfterStep,
        confirm_paid_api: settings.confirmPaidApi,
        force_paid_api: forcePaidApi,
        target_scene_id: targetSceneId,
        custom_instruction: customInstruction
      });
      setActiveRun(payload.run);
      restartRunStream();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const runAllSteps = () => {
    if (!activeRun) return;
    executeActiveRun({
      fromStep: Math.max(1, activeRun.current_step || 1),
      stopAfterStep: 8
    });
  };

  const runNextStep = () => {
    if (!activeRun) return;
    const nextStep = Math.min(8, (activeRun.current_step || 0) + 1);
    executeActiveRun({
      fromStep: nextStep,
      stopAfterStep: nextStep
    });
  };

  const runSingleStep = (stepNumber, customInstruction = "", runThroughEnd = false) => {
    if (!activeRun) return;
    executeActiveRun({
      fromStep: stepNumber,
      stopAfterStep: runThroughEnd ? 8 : stepNumber,
      customInstruction,
      forcePaidApi: true
    });
  };

  const regenerateScene = async (sceneId, customInstruction = "") => {
    if (!activeRun || runIsActive) return;
    setBusy(true);
    setError("");
    setLogs([`Regenerating ${sceneId}...`]);
    try {
      const payload = await api.regenerateScene(activeRun.id, sceneId, {
        from_step: 5,
        stop_after_step: 8,
        confirm_paid_api: settings.confirmPaidApi,
        force_paid_api: true,
        target_scene_id: sceneId,
        custom_instruction: customInstruction
      });
      setActiveRun(payload.run);
      restartRunStream();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const renderActiveRun = async () => {
    if (!activeRun) return;
    setBusy(true);
    setError("");
    setLogs(["Starting MP4 render..."]);
    try {
      const payload = await api.renderRun(activeRun.id, { fps: 30, quality: "standard", workers: 1 });
      setActiveRun(payload.run);
      restartRunStream();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const stopActiveRun = async () => {
    if (!activeRun || !runIsActive) return;
    setBusy(true);
    setError("");
    try {
      const payload = await api.stopRun(activeRun.id);
      setActiveRun(payload.run);
      setLogs((current) => [...current, "Stop requested from Studio."].slice(-160));
      await refreshRuns();
      restartRunStream();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const deleteRun = async (run) => {
    if (!run) return;
    const confirmed = window.confirm(`Delete this task and its generated files?\n\n${run.topic}`);
    if (!confirmed) return;
    setBusy(true);
    setError("");
    try {
      await api.deleteRun(run.id);
      setRuns((current) => current.filter((item) => item.id !== run.id));
      if (activeRun?.id === run.id) {
        setActiveRun(null);
        setLogs([]);
      }
      await refreshRuns();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const saveSettings = async () => {
    const nextSettings = mergeSettings(settings);
    window.localStorage.setItem("mavStudioSettings", JSON.stringify(nextSettings));
    setSettings(nextSettings);
    if (!activeRun) return;
    setBusy(true);
    setError("");
    try {
      const payload = await api.saveRunSettings(activeRun.id, nextSettings);
      setActiveRun(payload.run);
      if (runIsActive) {
        setLogs((current) => [...current, "Model/settings changes saved; later pipeline steps will use the updated mapping."].slice(-160));
      }
      await refreshRuns();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const systemStatus = useMemo(() => {
    if (error) return "Attention";
    if (activeRun?.status === "running" || activeRun?.status === "rendering") return "Running";
    return "Normal";
  }, [activeRun?.status, error]);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-row">
          <span className="brand-mark"><Clapperboard size={18} /></span>
          <strong>MAV Studio</strong>
        </div>
        <div className="status-card">
          <Activity size={16} />
          <span>System</span>
          <strong>{systemStatus}</strong>
        </div>
        <div className="sidebar-list">
          {runs.slice(0, 8).map((run) => (
            <button key={run.id} type="button" onClick={() => setActiveRun(run)} className={activeRunId === run.id ? "is-selected" : ""}>
              <span>{run.topic}</span>
              <small>{run.status}</small>
            </button>
          ))}
        </div>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <div>
            <p className="eyebrow">Dashboard</p>
            <h1>Video generation workspace</h1>
          </div>
          <button className="icon-button" type="button" onClick={refreshRuns} title="Refresh runs">
            <RefreshCw size={17} />
          </button>
        </header>

        {error && <div className="error-banner">{error}</div>}

        <TemplateGrid templates={templates} selectedId={selectedTemplate?.id} onSelect={selectTemplate} />

        <div className="main-grid">
          <DiscoveryPanel
            template={selectedTemplate}
            suggestions={suggestions}
            loading={loadingDiscovery}
            selectedSuggestionId={selectedSuggestionId}
            topic={topic}
            customAngle={customAngle}
            settings={settings}
            busy={busy}
            activeRun={activeRun}
            onRefresh={() => loadDiscovery(selectedTemplate)}
            onSelectSuggestion={selectSuggestion}
            onTopicChange={setTopic}
            onAngleChange={setCustomAngle}
            onSettingsChange={setSettings}
            onSaveSettings={saveSettings}
            onCreateRun={() => createRun({ execute: false })}
            onCreateAndRun={() => createRun({ execute: true })}
          />

          <PipelinePanel
            run={activeRun}
            logs={logs}
            busy={busy}
            onRefresh={refreshActiveRun}
            onRunAll={runAllSteps}
            onRunNextStep={runNextStep}
            onRunStep={runSingleStep}
            onRegenerateScene={regenerateScene}
            onRender={renderActiveRun}
            onStop={stopActiveRun}
            onDelete={deleteRun}
          />
        </div>

        <RunTable runs={runs} activeRunId={activeRunId} onSelectRun={setActiveRun} onDeleteRun={deleteRun} busy={busy} />
      </main>
    </div>
  );
}
