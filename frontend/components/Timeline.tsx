"use client";

import { useState } from "react";
import { ChartLegend, TooltipBox } from "@/components/charts";
import { STATUS_STYLE } from "@/components/ui";
import { dayNumber, formatDayTime, formatTime } from "@/lib/format";
import { STATUS_LABEL, type TimelineBar, type TimelineLane } from "@/lib/transform";

const LANE_HEIGHT = 30;
const BAR_HEIGHT = 18;
const HOUR_WIDTH = 34;
const AXIS_HEIGHT = 26;

interface Hover {
  bar: TimelineBar;
  x: number;
  y: number;
}

/** Gantt-style view. Lanes are resources, bars are flights or gate operations. */
export function Timeline({
  lanes,
  horizonStart,
  blockedLabel,
  minLabelMinutes = 60,
}: {
  lanes: TimelineLane[];
  horizonStart: string;
  blockedLabel: string;
  minLabelMinutes?: number;
}) {
  const [hover, setHover] = useState<Hover | null>(null);
  const bars = lanes.flatMap((lane) => lane.bars);
  if (!bars.length) {
    return <p className="p-4 text-muted">No operated flights match this selection.</p>;
  }
  const first = Math.floor(Math.min(...bars.map((bar) => bar.start)) / 60);
  const last = Math.ceil(Math.max(...bars.map((bar) => bar.end)) / 60);
  const width = (last - first) * HOUR_WIDTH;
  const height = lanes.length * LANE_HEIGHT;
  const x = (minute: number) =>
    Math.min(width, Math.max(0, (minute / 60 - first) * HOUR_WIDTH));
  const ticks = Array.from({ length: last - first + 1 }, (_, i) => first + i).filter(
    (hour) => hour % 3 === 0,
  );

  const show = (bar: TimelineBar, element: Element) => {
    const box = element.getBoundingClientRect();
    setHover({
      bar,
      x: Math.min(Math.max(box.left + box.width / 2, 130), window.innerWidth - 130),
      y: box.top,
    });
  };

  return (
    <div>
      <div className="px-4 pt-3">
        <ChartLegend
          items={[
            ...(["on_time", "delayed", "late"] as const).map((status) => ({
              label: STATUS_LABEL[status],
              color: STATUS_STYLE[status].color,
            })),
            { label: blockedLabel, color: "#aab3bf" },
          ]}
        />
      </div>
      <div className="flex">
        <div className="w-36 shrink-0 border-r border-line" style={{ paddingTop: AXIS_HEIGHT }}>
          {lanes.map((lane) => (
            <div
              key={lane.id}
              className="flex items-baseline gap-2 truncate px-3 leading-[30px]"
              style={{ height: LANE_HEIGHT }}
            >
              <span className="font-medium">{lane.id}</span>
              <span className="truncate text-xs text-muted">{lane.note.split(" · ")[0]}</span>
            </div>
          ))}
        </div>
        <div
          className="min-w-0 flex-1 overflow-x-auto"
          onScroll={() => setHover(null)}
          tabIndex={0}
          role="region"
          aria-label="Timeline, scrollable"
        >
          <svg width={width + 20} height={height + AXIS_HEIGHT} role="group">
            {lanes.map((lane, index) =>
              index % 2 ? null : (
                <rect
                  key={lane.id}
                  y={AXIS_HEIGHT + index * LANE_HEIGHT}
                  width={width}
                  height={LANE_HEIGHT}
                  fill="#f7f8fa"
                />
              ),
            )}
            {ticks.map((hour) => (
              <g key={hour} transform={`translate(${(hour - first) * HOUR_WIDTH},0)`}>
                <line
                  y1={AXIS_HEIGHT - 4}
                  y2={AXIS_HEIGHT + height}
                  stroke={hour % 24 ? "#e2e6eb" : "#8b96a5"}
                />
                <text x={3} y={15} fontSize={11} fill="var(--color-muted)">
                  {hour % 24 === 0 || hour === ticks[0] ? `D${dayNumber(hour * 60)} ` : ""}
                  {formatTime(horizonStart, hour * 60)}
                </text>
              </g>
            ))}
            {lanes.map((lane, index) => {
              const top = AXIS_HEIGHT + index * LANE_HEIGHT;
              return (
                <g key={lane.id} transform={`translate(0,${top})`}>
                  {lane.blocked.map((period) => (
                    <rect
                      key={period.start}
                      x={x(period.start)}
                      y={2}
                      width={x(period.end) - x(period.start)}
                      height={LANE_HEIGHT - 4}
                      fill="#aab3bf"
                      opacity={0.55}
                    >
                      <title>
                        {`${lane.id} ${blockedLabel.toLowerCase()}: ${formatDayTime(horizonStart, period.start)} to ${formatDayTime(horizonStart, period.end)}`}
                      </title>
                    </rect>
                  ))}
                  {lane.bars.map((bar) => (
                    <g
                      key={bar.id}
                      tabIndex={0}
                      role="img"
                      aria-label={`${bar.row.flight.flight_number}, ${lane.id}, ${formatDayTime(horizonStart, bar.start)} to ${formatDayTime(horizonStart, bar.end)}, ${STATUS_LABEL[bar.status]}`}
                      onPointerEnter={(event) => show(bar, event.currentTarget)}
                      onPointerLeave={() => setHover(null)}
                      onFocus={(event) => show(bar, event.currentTarget)}
                      onBlur={() => setHover(null)}
                    >
                      <rect
                        x={x(bar.start)}
                        width={x(bar.end) - x(bar.start)}
                        height={LANE_HEIGHT}
                        fill="transparent"
                      />
                      <rect
                        x={x(bar.start) + 1}
                        y={(LANE_HEIGHT - BAR_HEIGHT) / 2}
                        width={Math.max(3, x(bar.end) - x(bar.start) - 2)}
                        height={BAR_HEIGHT}
                        rx={3}
                        fill={STATUS_STYLE[bar.status].color}
                        opacity={hover && hover.bar.id !== bar.id ? 0.75 : 1}
                      />
                      {bar.end - bar.start >= minLabelMinutes && (
                        <text
                          x={(x(bar.start) + x(bar.end)) / 2}
                          y={LANE_HEIGHT / 2 + 4}
                          textAnchor="middle"
                          fontSize={11}
                          fill="#0b0b0b"
                          pointerEvents="none"
                        >
                          {bar.label}
                        </text>
                      )}
                    </g>
                  ))}
                </g>
              );
            })}
          </svg>
        </div>
      </div>
      {hover && (
        <div
          className="pointer-events-none fixed z-50 w-60 -translate-x-1/2 -translate-y-full pb-1.5"
          style={{ left: hover.x, top: hover.y }}
        >
          <BarTooltip bar={hover.bar} horizonStart={horizonStart} />
        </div>
      )}
    </div>
  );
}

function BarTooltip({ bar, horizonStart }: { bar: TimelineBar; horizonStart: string }) {
  const { flight, plan, delay, aircraftChanged, gateChanged } = bar.row;
  return (
    <TooltipBox title={`${flight.flight_number} ${flight.origin}–${flight.destination}`}>
      <p>
        {formatDayTime(horizonStart, bar.start)} to {formatDayTime(horizonStart, bar.end)}
      </p>
      <p>{delay ? `${delay} min late` : "On schedule"}</p>
      <p>
        Aircraft {plan.aircraft_id}
        {aircraftChanged && ` (planned ${flight.scheduled_aircraft})`}
      </p>
      <p>
        Hub gate {plan.gate_id}
        {gateChanged && ` (planned ${flight.scheduled_gate})`}
      </p>
    </TooltipBox>
  );
}
