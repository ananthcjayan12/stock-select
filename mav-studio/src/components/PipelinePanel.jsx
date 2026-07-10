import { useEffect, useState } from "react";
import { Download, ExternalLink, Film, Loader2, Play, RefreshCw, RotateCcw, Square, StepForward, Trash2 } from "lucide-react";
import { assetUrl } from "../api/client";

const STEPS = [
  "Inputs",
  "Script",
  "Audio",
  "Timing",
  "Scenes",
  "Validate",
  "Preview",
  "QA"
];

function formatUsd(value) {
  const number = Number(value || 0);
  if (!Number.isFinite(number)) return "$0.0000";
  if (number >= 1) return `$${number.toFixed(2)}`;
  return `$${number.toFixed(4)}`;
}

function formatNumber(value) {
  return Number(value || 0).toLocaleString();
}

export function PipelinePanel({
  run,
  logs,
  onRefresh,
  onRunAll,
  onRunNextStep,
  onRunStep,
  onRegenerateScene,
  onRender,
  onStop,
  onDelete,
  busy
}) {
  const [sceneNotes, setSceneNotes] = useState({});
  const [stepNotes, setStepNotes] = useState({});
  const [selectedStep, setSelectedStep] = useState(1);
  const artifacts = run?.artifacts || {};
  const files = artifacts.files || [];
  const scenes = artifacts.scenes || [];
  const costSummary = artifacts.cost_summary || null;
  const costRows = Object.entries(costSummary?.by_task || {}).sort((left, right) => {
    return Number(right[1]?.estimated_cost_usd || 0) - Number(left[1]?.estimated_cost_usd || 0);
  });
  const activeStep = run?.current_step || 0;
  const runActive = run?.status === "running" || run?.status === "rendering";
  const runWorking = busy || runActive;
  const selectedStepLabel = STEPS[selectedStep - 1] || "Step";
  const assetVersion = run?.updated_at ? encodeURIComponent(run.updated_at) : "";

  useEffect(() => {
    if (!run?.id) return;
    setSelectedStep(Math.max(1, Math.min(activeStep || 1, STEPS.length)));
  }, [run?.id, activeStep]);

  const updateSceneNote = (sceneId, value) => {
    setSceneNotes((current) => ({ ...current, [sceneId]: value }));
  };

  const updateStepNote = (value) => {
    setStepNotes((current) => ({ ...current, [selectedStep]: value }));
  };

  const versionedAssetUrl = (path) => {
    const url = assetUrl(path);
    if (!url || !assetVersion) return url;
    return `${url}${url.includes("?") ? "&" : "?"}v=${assetVersion}`;
  };

  const runSelectedStep = (runThroughEnd = false) => {
    onRunStep?.(selectedStep, stepNotes[selectedStep] || "", runThroughEnd);
  };

  const regenerateScene = async (scene) => {
    await onRegenerateScene?.(scene.id, sceneNotes[scene.id] || "");
  };

  return (
    <section className="section-block pipeline-block">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Pipeline</p>
          <h2>{run ? run.topic : "No active run"}</h2>
        </div>
        <div className="button-cluster">
          <button className="icon-button" type="button" onClick={onRefresh} disabled={!run} title="Refresh run">
            <RefreshCw size={17} />
          </button>
          <button className="danger-button" type="button" onClick={onStop} disabled={!run || !runActive} title="Stop generation">
            <Square size={15} />
            Stop
          </button>
          <button className="primary-button" type="button" onClick={onRunAll} disabled={!run || runWorking} title="Run all steps">
            {runWorking ? <Loader2 size={16} className="spin" /> : <Play size={16} />}
            Run all
          </button>
          <button
            className="secondary-button"
            type="button"
            onClick={onRunNextStep}
            disabled={!run || runWorking || activeStep >= STEPS.length}
            title="Run next step"
          >
            <StepForward size={16} />
            Run next
          </button>
          <button className="icon-button" type="button" onClick={onRender} disabled={!run || runWorking} title="Render MP4">
            <Film size={17} />
          </button>
          <button className="icon-button danger-icon" type="button" onClick={() => onDelete?.(run)} disabled={!run || busy} title="Delete task">
            <Trash2 size={17} />
          </button>
        </div>
      </div>

      {run && (
        <>
          <div className="run-summary">
            <span className={`status-pill status-${run.status}`}>{run.status}</span>
            <span>{run.id}</span>
          </div>

          <div className="stepper">
            {STEPS.map((step, index) => {
              const stepNumber = index + 1;
              const state = activeStep > stepNumber ? "done" : activeStep === stepNumber ? "active" : "";
              const selected = selectedStep === stepNumber ? "selected" : "";
              return (
                <button
                  className={`step ${state} ${selected}`}
                  key={step}
                  type="button"
                  onClick={() => setSelectedStep(stepNumber)}
                  disabled={runWorking}
                  title={`Select step ${stepNumber}`}
                  aria-label={`Select step ${stepNumber}: ${step}`}
                >
                  <span>{stepNumber}</span>
                  <strong>{step}</strong>
                </button>
              );
            })}
          </div>

          <div className="step-regenerator">
            <div className="step-regenerator-header">
              <div>
                <strong>{selectedStep}. {selectedStepLabel}</strong>
                <small>{activeStep >= selectedStep ? "Past step" : "Upcoming step"}</small>
              </div>
              <div className="button-cluster">
                <button className="secondary-button" type="button" onClick={() => runSelectedStep(false)} disabled={runWorking}>
                  <RotateCcw size={15} />
                  Run step
                </button>
                <button className="primary-button" type="button" onClick={() => runSelectedStep(true)} disabled={runWorking}>
                  <StepForward size={15} />
                  Regenerate from step
                </button>
              </div>
            </div>
            <textarea
              value={stepNotes[selectedStep] || ""}
              onChange={(event) => updateStepNote(event.target.value)}
              placeholder="Optional prompt for this step"
              disabled={runWorking}
            />
          </div>

          {artifacts.preview_url && (
            <div className="preview-frame">
              <iframe src={versionedAssetUrl(artifacts.preview_url)} title="Run preview" />
            </div>
          )}

          <div className="panel-grid">
            <div className="log-panel">
              <div className="mini-heading">Logs</div>
              <pre>{logs.length ? logs.slice(-80).join("\n") : "Waiting for events..."}</pre>
            </div>

            <div className="side-panel-stack">
              <div className="artifact-panel">
                <div className="mini-heading">Artifacts</div>
                <div className="artifact-list">
                  {files.map((file) => (
                    <a href={assetUrl(file.url)} target="_blank" rel="noreferrer" key={file.path}>
                      <span>{file.path}</span>
                      <ExternalLink size={14} />
                    </a>
                  ))}
                  {artifacts.mp4_url && (
                    <a href={assetUrl(artifacts.mp4_url)} target="_blank" rel="noreferrer">
                      <span>Download MP4</span>
                      <Download size={14} />
                    </a>
                  )}
                </div>
              </div>
              {costSummary && (
                <div className="cost-panel">
                  <div className="mini-heading">Cost</div>
                  <div className="cost-total">
                    <strong>{formatUsd(costSummary.estimated_cost_usd)}</strong>
                    <span>{formatNumber(costSummary.priced_records)} priced / {formatNumber(costSummary.unpriced_records)} unpriced</span>
                  </div>
                  <div className="cost-task-list">
                    {costRows.map(([task, item]) => (
                      <div className="cost-task-row" key={task}>
                        <span>{task}</span>
                        <strong>{formatUsd(item.estimated_cost_usd)}</strong>
                        <small>
                          {formatNumber(item.calls)} calls, {formatNumber((item.input_tokens || 0) + (item.output_tokens || 0))} tokens
                        </small>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {scenes.length > 0 && (
            <div className="scene-grid">
              {scenes.map((scene) => (
                <div className="scene-card" key={scene.id}>
                  <div className="scene-card-header">
                    <div>
                      <strong>{scene.id}</strong>
                      <small>{Number(scene.duration || 0).toFixed(1)}s</small>
                    </div>
                    <a href={assetUrl(scene.url)} target="_blank" rel="noreferrer" title={`Open ${scene.id}`}>
                      <ExternalLink size={14} />
                    </a>
                  </div>
                  <div className="scene-preview-frame">
                    <iframe src={versionedAssetUrl(scene.url)} title={`${scene.id} preview`} allow="autoplay" />
                  </div>
                  <label className="scene-note">
                    <span>Regeneration note</span>
                    <textarea
                      rows={3}
                      value={sceneNotes[scene.id] || ""}
                      onChange={(event) => updateSceneNote(scene.id, event.target.value)}
                      placeholder="Optional direction for this scene"
                      disabled={runWorking}
                    />
                  </label>
                  <button
                    className="secondary-button scene-regen-button"
                    type="button"
                    onClick={() => regenerateScene(scene)}
                    disabled={runWorking}
                    title={`Regenerate ${scene.id}`}
                  >
                    <RotateCcw size={15} />
                    Regenerate
                  </button>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}
