import { formatDifference, formatImprovement, formatMetric } from "@/lib/format";
import type { MetricComparison } from "@/types/api";

function tone(row: MetricComparison): string {
  if (!row.difference || row.higher_is_better === null) return "text-muted";
  return row.difference > 0 === row.higher_is_better ? "text-good-ink" : "text-critical-ink";
}

export function ComparisonTable({ rows }: { rows: MetricComparison[] }) {
  if (!rows.length) {
    return (
      <p className="p-4 text-muted">
        No comparison: the rule-based baseline produced no schedule under these rules.
      </p>
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="table">
        <thead>
          <tr>
            <th>Metric</th>
            <th className="num">Baseline</th>
            <th className="num">Optimized</th>
            <th className="num">Difference</th>
            <th className="num">Relative change</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.metric}>
              <td>
                {row.label}
                {!["ratio", "min", "flights", "passengers"].includes(row.unit) && (
                  <span className="text-xs text-muted"> ({row.unit})</span>
                )}
              </td>
              <td className="num">{formatMetric(row.baseline, row.unit)}</td>
              <td className="num">{formatMetric(row.optimized, row.unit)}</td>
              <td className="num">{formatDifference(row.difference, row.unit)}</td>
              <td className={`num whitespace-nowrap ${tone(row)}`}>
                {formatImprovement(row.improvement_percent)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
