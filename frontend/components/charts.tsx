"use client";

import type { ReactNode } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { STATUS_STYLE } from "@/components/ui";
import { formatNumber } from "@/lib/format";
import { STATUS_LABEL, STATUS_ORDER, type FlightStatus } from "@/lib/transform";

const TICK = { fill: "var(--color-muted)", fontSize: 12 };
const AXIS_LINE = { stroke: "#b8c1cc" };
const GRID = "#e7eaee";

export function ChartLegend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          <span className="size-2.5 rounded-[2px]" style={{ background: item.color }} />
          {item.label}
        </li>
      ))}
    </ul>
  );
}

export const PLAN_LEGEND = [
  { label: "Baseline", color: "var(--color-baseline)" },
  { label: "Optimized", color: "var(--color-optimized)" },
];

export function TooltipBox({ title, children }: { title: ReactNode; children: ReactNode }) {
  return (
    <div className="rounded border border-line bg-surface px-3 py-2 text-xs shadow-md">
      <p className="mb-1 font-medium">{title}</p>
      {children}
    </div>
  );
}

interface TooltipContentProps {
  active?: boolean;
  label?: string | number;
  payload?: readonly { name?: string | number; value?: unknown; color?: string }[];
}

function seriesTooltip(unit: string, format: (value: number) => string = formatNumber) {
  return function SeriesTooltip({ active, payload, label }: TooltipContentProps) {
    if (!active || !payload?.length) return null;
    return (
      <TooltipBox title={label}>
        {payload.map((entry) => (
          <p key={entry.name} className="flex items-center gap-2">
            <span className="h-0.5 w-3" style={{ background: entry.color }} />
            <span className="font-semibold">
              {format(Number(entry.value))} {unit}
            </span>
            <span className="text-muted">{entry.name}</span>
          </p>
        ))}
      </TooltipBox>
    );
  };
}

export interface PairDatum {
  label: string;
  baseline: number;
  optimized: number;
}

/** Grouped columns comparing both plans over ordered categories. */
export function PairColumns({
  data,
  unit,
  xLabel,
  yLabel,
  height = 250,
}: {
  data: PairDatum[];
  unit: string;
  xLabel: string;
  yLabel: string;
  height?: number;
}) {
  return (
    <>
      <ChartLegend items={PLAN_LEGEND} />
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={data} barGap={2} margin={{ top: 4, right: 4, bottom: 18, left: 4 }}>
          <CartesianGrid vertical={false} stroke={GRID} />
          <XAxis
            dataKey="label"
            interval={0}
            tick={{ ...TICK, fontSize: 11 }}
            tickLine={false}
            axisLine={AXIS_LINE}
            label={{ value: xLabel, position: "insideBottom", offset: -12, ...TICK }}
          />
          <YAxis
            tick={TICK}
            tickLine={false}
            axisLine={false}
            allowDecimals={false}
            width={40}
            label={{ value: yLabel, angle: -90, position: "insideLeft", ...TICK }}
          />
          <Tooltip cursor={{ fill: "var(--color-plane)" }} content={seriesTooltip(unit)} />
          <Bar
            name="Baseline"
            dataKey="baseline"
            fill="var(--color-baseline)"
            maxBarSize={24}
            radius={[4, 4, 0, 0]}
            isAnimationActive={false}
          />
          <Bar
            name="Optimized"
            dataKey="optimized"
            fill="var(--color-optimized)"
            maxBarSize={24}
            radius={[4, 4, 0, 0]}
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </>
  );
}

/** Grouped horizontal bars with a value at each tip. */
export function PairBars({
  data,
  unit,
  labelWidth = 150,
}: {
  data: PairDatum[];
  unit: string;
  labelWidth?: number;
}) {
  const label = {
    position: "right" as const,
    fill: "var(--color-ink)",
    fontSize: 12,
    formatter: (value: unknown) => formatNumber(Math.round(Number(value))),
  };
  return (
    <>
      <ChartLegend items={PLAN_LEGEND} />
      <ResponsiveContainer width="100%" height={data.length * 50 + 20}>
        <BarChart data={data} layout="vertical" barGap={2} margin={{ right: 60, left: 0 }}>
          <XAxis type="number" hide />
          <YAxis
            type="category"
            dataKey="label"
            tick={TICK}
            tickLine={false}
            axisLine={AXIS_LINE}
            width={labelWidth}
          />
          <Tooltip cursor={{ fill: "var(--color-plane)" }} content={seriesTooltip(unit)} />
          <Bar
            name="Baseline"
            dataKey="baseline"
            fill="var(--color-baseline)"
            barSize={14}
            radius={[0, 4, 4, 0]}
            isAnimationActive={false}
          >
            <LabelList dataKey="baseline" {...label} />
          </Bar>
          <Bar
            name="Optimized"
            dataKey="optimized"
            fill="var(--color-optimized)"
            barSize={14}
            radius={[0, 4, 4, 0]}
            isAnimationActive={false}
          >
            <LabelList dataKey="optimized" {...label} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </>
  );
}

/** Percentage improvement per metric around a zero line. */
export function ImprovementBars({ data }: { data: { label: string; value: number }[] }) {
  const better = "var(--color-optimized)";
  const worse = "var(--color-critical)";
  const signed = (value: number) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${formatNumber(Math.abs(Number(value.toFixed(1))))}%`;
  return (
    <>
      <ChartLegend
        items={[
          { label: "Better than baseline", color: better },
          { label: "Worse than baseline", color: worse },
        ]}
      />
      <ResponsiveContainer width="100%" height={data.length * 32 + 20}>
        <BarChart data={data} layout="vertical" margin={{ right: 52, left: 0 }}>
          <XAxis
            type="number"
            hide
            domain={[(min: number) => Math.min(0, min), (max: number) => Math.max(0, max)]}
            // Room for the value labels beside negative bars at any chart width.
            padding={{ left: data.some((item) => item.value < 0) ? 52 : 0 }}
          />
          <YAxis
            type="category"
            dataKey="label"
            tick={TICK}
            tickLine={false}
            axisLine={false}
            width={150}
          />
          <Tooltip cursor={{ fill: "var(--color-plane)" }} content={seriesTooltip("", signed)} />
          <ReferenceLine x={0} stroke="#b8c1cc" />
          <Bar
            name="Improvement"
            dataKey="value"
            barSize={16}
            radius={[0, 4, 4, 0]}
            isAnimationActive={false}
          >
            {data.map((item) => (
              <Cell key={item.label} fill={item.value >= 0 ? better : worse} />
            ))}
            <LabelList
              dataKey="value"
              position="right"
              fill="var(--color-ink)"
              fontSize={12}
              formatter={(value: unknown) => signed(Number(value))}
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </>
  );
}

/** One stacked bar per plan with counts listed in a table below. */
export function StatusBars({
  plans,
}: {
  plans: { label: string; counts: Record<FlightStatus, number> }[];
}) {
  return (
    <div>
      <div className="space-y-3">
        {plans.map(({ label, counts }) => (
          <div key={label}>
            <p className="mb-1 text-xs text-muted">{label}</p>
            <div className="flex h-5 gap-0.5" aria-hidden>
              {STATUS_ORDER.filter((status) => counts[status] > 0).map((status) => (
                <div
                  key={status}
                  className="first:rounded-l-[3px] last:rounded-r-[3px]"
                  style={{ flexGrow: counts[status], background: STATUS_STYLE[status].color }}
                  title={`${STATUS_LABEL[status]}: ${counts[status]}`}
                />
              ))}
            </div>
          </div>
        ))}
      </div>
      <table className="table mt-4">
        <thead>
          <tr>
            <th className="!pl-0">Status</th>
            {plans.map((plan) => (
              <th key={plan.label} className="num">
                {plan.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {STATUS_ORDER.map((status) => {
            const { icon: Icon, color } = STATUS_STYLE[status];
            return (
              <tr key={status}>
                <td className="!pl-0">
                  <span className="flex items-center gap-2">
                    <Icon size={15} aria-hidden style={{ color }} />
                    {STATUS_LABEL[status]}
                  </span>
                </td>
                {plans.map((plan) => (
                  <td key={plan.label} className="num">
                    {plan.counts[status]}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
