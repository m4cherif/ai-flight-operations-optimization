const EMPTY = "–";

const integer = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const decimal = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return EMPTY;
  return Number.isInteger(value) ? integer.format(value) : decimal.format(value);
}

export function formatPercent(ratio: number | null | undefined): string {
  return ratio === null || ratio === undefined ? EMPTY : `${decimal.format(ratio * 100)}%`;
}

/** Value of a compared metric in its own unit. */
export function formatMetric(value: number | null, unit: string): string {
  if (value === null) return EMPTY;
  if (unit === "ratio") return formatPercent(value);
  if (unit === "min") return `${formatNumber(value)} min`;
  return formatNumber(value);
}

/** Signed difference; ratios are shown in percentage points. */
export function formatDifference(value: number | null, unit: string): string {
  if (value === null) return EMPTY;
  const scaled = unit === "ratio" ? value * 100 : value;
  const rounded = Number(scaled.toFixed(1));
  const sign = rounded > 0 ? "+" : rounded < 0 ? "−" : "";
  const suffix = unit === "ratio" ? " pp" : unit === "min" ? " min" : "";
  return `${sign}${formatNumber(Math.abs(rounded))}${suffix}`;
}

export function formatImprovement(percent: number | null): string {
  if (percent === null) return EMPTY;
  const rounded = Number(percent.toFixed(1));
  if (rounded === 0) return "No change";
  return `${decimal.format(Math.abs(rounded))}% ${rounded > 0 ? "better" : "worse"}`;
}

function moment(horizonStart: string, minute: number): Date {
  return new Date(new Date(horizonStart).getTime() + minute * 60_000);
}

export function formatTime(horizonStart: string, minute: number | null): string {
  return minute === null ? EMPTY : moment(horizonStart, minute).toISOString().slice(11, 16);
}

export function dayNumber(minute: number): number {
  return Math.floor(minute / 1440) + 1;
}

/** "D1 06:30": day of the planning horizon and UTC time. */
export function formatDayTime(horizonStart: string, minute: number | null): string {
  return minute === null
    ? EMPTY
    : `D${dayNumber(minute)} ${formatTime(horizonStart, minute)}`;
}

export function formatDate(iso: string): string {
  return `${new Date(iso).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  })}, ${iso.slice(11, 16)} UTC`;
}
