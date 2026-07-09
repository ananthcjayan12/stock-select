import { CircleDot } from "lucide-react";

export function RunTable({ runs, activeRunId, onSelectRun }) {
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
          <button
            key={run.id}
            type="button"
            className={activeRunId === run.id ? "is-selected" : ""}
            onClick={() => onSelectRun(run)}
          >
            <CircleDot size={14} />
            <span>{run.topic}</span>
            <small>{run.status}</small>
          </button>
        ))}
      </div>
    </section>
  );
}
