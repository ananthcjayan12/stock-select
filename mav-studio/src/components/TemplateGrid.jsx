import {
  Car,
  Goal,
  Globe2,
  Landmark,
  LineChart,
  SplitSquareHorizontal
} from "lucide-react";
import { assetUrl } from "../api/client";

const ICONS = {
  car: Car,
  goal: Goal,
  "globe-2": Globe2,
  landmark: Landmark,
  "line-chart": LineChart,
  "split-square-horizontal": SplitSquareHorizontal
};

export function TemplateGrid({ templates, selectedId, onSelect }) {
  return (
    <section className="section-block">
      <div className="section-heading">
        <div>
          <p className="eyebrow">Templates</p>
          <h2>Production styles</h2>
        </div>
      </div>

      <div className="template-grid">
        {templates.map((template) => {
          const Icon = ICONS[template.icon] || LineChart;
          const selected = selectedId === template.id;
          return (
            <button
              key={template.id}
              className={`template-card ${selected ? "is-selected" : ""}`}
              type="button"
              onClick={() => onSelect(template)}
              style={{ "--accent": template.color }}
            >
              <div className="template-preview" aria-hidden="true">
                <iframe src={assetUrl(template.preview_url)} title="" tabIndex="-1" />
              </div>
              <div className="template-meta">
                <span className="icon-pill"><Icon size={17} /></span>
                <span>
                  <strong>{template.name}</strong>
                  <small>{template.description}</small>
                </span>
              </div>
            </button>
          );
        })}
      </div>
    </section>
  );
}
