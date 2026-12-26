"use client";

import { Database, Radio } from "lucide-react";
import { useScenario } from "@/features/scenario/ScenarioProvider";
import { formatDate } from "@/lib/format";

export function scenarioLabel(name: string, severity: string): string {
  return severity === "none" ? name : `${name} – ${severity}`;
}

export function ScenarioBar() {
  const { report, scenarioId, selectScenario, source, solving, result } = useScenario();
  const live = source?.kind === "live";
  return (
    <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-4 gap-y-2">
      <label className="flex min-w-0 items-center gap-2">
        <span className="hidden text-muted sm:inline">Scenario</span>
        <select
          aria-label="Scenario"
          className="control min-w-0 max-w-full font-medium"
          value={live ? "live" : scenarioId}
          disabled={!report || solving}
          onChange={(event) => void selectScenario(event.target.value)}
        >
          {live && (
            <option value="live">
              Live: {result && scenarioLabel(result.scenario.name, result.scenario.severity)}
            </option>
          )}
          {!report && <option value={scenarioId}>Loading scenarios…</option>}
          {report?.entries.map((entry) => (
            <option key={entry.scenario_id} value={entry.scenario_id}>
              {scenarioLabel(entry.name, entry.severity)}
            </option>
          ))}
        </select>
      </label>
      {source && (
        <span className="flex items-center gap-1.5 text-xs text-muted" data-testid="result-source">
          {live ? <Radio size={14} aria-hidden /> : <Database size={14} aria-hidden />}
          {source.kind === "live"
            ? `Live optimization result, ${formatDate(source.finishedAt)}`
            : `Precomputed demonstration result, solved ${formatDate(source.generatedAt)}`}
        </span>
      )}
    </div>
  );
}
