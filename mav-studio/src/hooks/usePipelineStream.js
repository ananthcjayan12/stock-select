import { useEffect } from "react";
import { API_BASE } from "../api/client";

export function usePipelineStream(runId, onEvent, streamToken = 0) {
  useEffect(() => {
    if (!runId || !onEvent) return undefined;

    const source = new EventSource(`${API_BASE}/api/runs/${runId}/stream?tail_bytes=24000&token=${streamToken}`);
    source.onmessage = (event) => {
      try {
        onEvent(JSON.parse(event.data));
      } catch {
        onEvent({ type: "log", line: event.data });
      }
    };
    source.onerror = () => {
      source.close();
    };

    return () => source.close();
  }, [runId, onEvent, streamToken]);
}
