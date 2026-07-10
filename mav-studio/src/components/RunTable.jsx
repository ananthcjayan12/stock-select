import { CircleDot, Trash2 } from "lucide-react";

export function RunTable({ runs, activeRunId, onSelectRun, onDeleteRun, busy }) {
  return (
    <section className="section-block runs-block">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Recent runs</p>
          <h2>Workspace queue</h2>
        </div>
      </div>
      <div className="run-table">
        {runs.map((run) => (
          <div className={`run-row ${activeRunId === run.id ? "is-selected" : ""}`} key={run.id}>
            <button
              type="button"
              className="run-select-button"
              onClick={() => onSelectRun(run)}
            >
              <CircleDot size={14} />
              <span>{run.topic}</span>
              <small>{run.status}</small>
            </button>
            <button
              type="button"
              className="icon-button danger-icon run-delete-button"
              onClick={() => onDeleteRun?.(run)}
              disabled={busy}
              title="Delete task"
              aria-label={`Delete ${run.topic}`}
            >
              <Trash2 size={15} />
            </button>
          </div>
        ))}
        {!runs.length && (
          <div className="empty-state">No tasks yet.</div>
        )}
      </div>
    </section>
  );
}
