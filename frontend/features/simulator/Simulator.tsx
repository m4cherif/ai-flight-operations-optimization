"use client";

import { Play, Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent, type ReactNode } from "react";
import { scenarioLabel } from "@/components/ScenarioBar";
import { ErrorNotice, Loading, PageHeader, Panel, SolverBadge } from "@/components/ui";
import { useScenario, type ApiState } from "@/features/scenario/ScenarioProvider";
import { formatDayTime, formatNumber, formatPercent } from "@/lib/format";
import type { BenchmarkEntry, Dataset, ObjectiveWeights, TimeWindow } from "@/types/api";
import { buildRequest, DEFAULT_FORM, validateForm, type SimulatorForm } from "./request";

const WEIGHT_FIELDS: { key: keyof ObjectiveWeights; label: string; step: number }[] = [
  { key: "delay_minute", label: "Per delay minute", step: 0.1 },
  { key: "passenger_delay_minute", label: "Per passenger delay minute", step: 0.01 },
  { key: "cancelled_flight", label: "Per cancelled flight", step: 100 },
  { key: "cancelled_passenger", label: "Per passenger on a cancelled flight", step: 1 },
  { key: "aircraft_reassignment", label: "Per aircraft change", step: 10 },
  { key: "gate_reassignment", label: "Per gate change", step: 5 },
  { key: "priority_step", label: "Cancellation surcharge per priority level", step: 0.05 },
];

function ApiNotice({ api }: { api: ApiState }) {
  if (api === "online") return null;
  const text: Record<Exclude<ApiState, "online">, ReactNode> = {
    static: (
      <>
        This build shows precomputed results only. To run the solver, start the backend with{" "}
        <code>flightops serve</code>, set{" "}
        <code>NEXT_PUBLIC_API_BASE_URL=http://localhost:8000</code> in{" "}
        <code>frontend/.env.local</code>, and restart the frontend.
      </>
    ),
    checking: "Checking the optimization backend…",
    offline: (
      <>
        The configured optimization backend does not respond. Start it with{" "}
        <code>flightops serve</code> and reload this page. Precomputed scenarios still work.
      </>
    ),
  };
  return (
    <p role="status" className="rounded bg-accent-soft px-4 py-3 [&_code]:font-semibold [&_code]:break-words">
      {text[api]}
    </p>
  );
}

function ScenarioPicker({ entries }: { entries: BenchmarkEntry[] }) {
  const { scenarioId, selectScenario, solving, source } = useScenario();
  return (
    <div className="relative overflow-x-auto">
      <table className="table">
        <thead>
          <tr>
            <th>Scenario</th>
            <th>Solver status</th>
            <th className="num max-sm:hidden">Gap</th>
            <th>
              <span className="sr-only">Action</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => {
            const selected = source?.kind === "precomputed" && entry.scenario_id === scenarioId;
            return (
              <tr key={entry.scenario_id} className={selected ? "bg-accent-soft" : undefined}>
                <td className="font-medium sm:whitespace-nowrap">{scenarioLabel(entry.name, entry.severity)}</td>
                <td>{entry.optimized_stats.status}</td>
                <td className="num max-sm:hidden">
                  {formatPercent(entry.optimized_stats.optimality_gap)}
                </td>
                <td className="!py-1 text-right">
                  <button
                    type="button"
                    className="button !h-8"
                    aria-label={`Load ${scenarioLabel(entry.name, entry.severity)}`}
                    disabled={selected || solving}
                    onClick={() => void selectScenario(entry.scenario_id)}
                  >
                    {selected ? "Loaded" : "Load"}
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function Group({ legend, children }: { legend: string; children: ReactNode }) {
  return (
    <fieldset className="border-t border-line py-4 first:border-t-0 first:pt-0">
      <legend className="float-left mb-2 w-full font-medium">{legend}</legend>
      <div className="clear-both flex flex-wrap items-end gap-3">{children}</div>
    </fieldset>
  );
}

function NumberField({
  label,
  value,
  onChange,
  ...input
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  onChange: (value: number) => void;
}) {
  return (
    <label className="flex flex-col gap-1 text-xs text-muted">
      {label}
      <input
        type="number"
        className="control w-36 text-sm"
        value={Number.isNaN(value) ? "" : value}
        onChange={(event) => onChange(event.target.valueAsNumber)}
        {...input}
      />
    </label>
  );
}

function WindowFields({
  problem,
  value,
  onChange,
}: {
  problem: Dataset;
  value: TimeWindow;
  onChange: (value: TimeWindow) => void;
}) {
  const hours = Array.from({ length: problem.horizon_minutes / 60 + 1 }, (_, i) => i * 60);
  return (["start", "end"] as const).map((edge) => (
    <label key={edge} className="flex flex-col gap-1 text-xs text-muted">
      {edge === "start" ? "From (UTC)" : "To (UTC)"}
      <select
        className="control text-sm"
        value={value[edge]}
        onChange={(event) => onChange({ ...value, [edge]: Number(event.target.value) })}
      >
        {hours.map((minute) => (
          <option key={minute} value={minute}>
            {formatDayTime(problem.horizon_start, minute)}
          </option>
        ))}
      </select>
    </label>
  ));
}

function Toggles({
  label,
  options,
  selected,
  onChange,
}: {
  label: string;
  options: string[];
  selected: string[];
  onChange: (selected: string[]) => void;
}) {
  return (
    <div role="group" aria-label={label} className="flex w-full flex-wrap gap-1.5">
      {options.map((id) => {
        const active = selected.includes(id);
        return (
          <button
            key={id}
            type="button"
            aria-pressed={active}
            onClick={() =>
              onChange(active ? selected.filter((other) => other !== id) : [...selected, id])
            }
            className={`h-8 rounded border px-2.5 text-xs disabled:opacity-55 ${
              active
                ? "border-accent bg-accent font-medium text-white"
                : "border-[#b8c1cc] bg-surface"
            }`}
          >
            {id}
          </button>
        );
      })}
    </div>
  );
}

function LiveForm({ problem, entries }: { problem: Dataset; entries: BenchmarkEntry[] }) {
  const { api, solving, runLive } = useScenario();
  const [form, setForm] = useState<SimulatorForm>(DEFAULT_FORM);
  const [problems, setProblems] = useState<string[]>([]);
  const [finished, setFinished] = useState(false);
  const set = (patch: Partial<SimulatorForm>) => setForm({ ...form, ...patch });

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const found = validateForm(form);
    setProblems(found);
    setFinished(false);
    if (!found.length) setFinished(await runLive(buildRequest(form)));
  };
  const setDelay = (index: number, patch: Partial<SimulatorForm["delays"][number]>) =>
    set({ delays: form.delays.map((d, i) => (i === index ? { ...d, ...patch } : d)) });

  return (
    <form onSubmit={(event) => void submit(event)} noValidate>
      <fieldset disabled={api !== "online" || solving} className="min-w-0">
        <Group legend="Starting scenario">
          <select
            aria-label="Starting scenario"
            className="control"
            value={form.base}
            onChange={(event) => set({ base: event.target.value })}
          >
            <option value="">Published schedule, no disruptions</option>
            {entries.map((entry) => (
              <option key={entry.scenario_id} value={entry.scenario_id}>
                {scenarioLabel(entry.name, entry.severity)}
              </option>
            ))}
          </select>
        </Group>
        <Group legend="Aircraft unavailability">
          <Toggles
            label="Unavailable aircraft"
            options={problem.aircraft.map((a) => a.aircraft_id)}
            selected={form.aircraft}
            onChange={(aircraft) => set({ aircraft })}
          />
          <WindowFields
            problem={problem}
            value={form.aircraftWindow}
            onChange={(aircraftWindow) => set({ aircraftWindow })}
          />
        </Group>
        <Group legend="Gate closures">
          <Toggles
            label="Closed gates"
            options={problem.gates.map((g) => g.gate_id)}
            selected={form.gates}
            onChange={(gates) => set({ gates })}
          />
          <WindowFields
            problem={problem}
            value={form.gateWindow}
            onChange={(gateWindow) => set({ gateWindow })}
          />
        </Group>
        <Group legend="Incoming flight delays">
          {form.delays.map((delay, index) => (
            <div key={index} className="flex w-full flex-wrap items-end gap-3">
              <label className="flex flex-col gap-1 text-xs text-muted">
                Flight
                <select
                  className="control text-sm"
                  value={delay.flightId}
                  onChange={(event) => setDelay(index, { flightId: event.target.value })}
                >
                  {problem.flights.map((flight) => (
                    <option key={flight.flight_id} value={flight.flight_id}>
                      {flight.flight_number} {flight.origin}–{flight.destination}{" "}
                      {formatDayTime(problem.horizon_start, flight.scheduled_departure)}
                    </option>
                  ))}
                </select>
              </label>
              <NumberField
                label="Delay (min)"
                min={1}
                max={720}
                value={delay.minutes}
                onChange={(minutes) => setDelay(index, { minutes })}
              />
              <button
                type="button"
                className="button !px-2.5"
                aria-label={`Remove delay ${index + 1}`}
                onClick={() => set({ delays: form.delays.filter((_, i) => i !== index) })}
              >
                <Trash2 size={16} aria-hidden />
              </button>
            </div>
          ))}
          <button
            type="button"
            className="button"
            disabled={form.delays.length >= 50}
            onClick={() => {
              const inbound = problem.flights.find((f) => f.destination === problem.hub);
              if (inbound)
                set({ delays: [...form.delays, { flightId: inbound.flight_id, minutes: 60 }] });
            }}
          >
            <Plus size={16} aria-hidden /> Add flight delay
          </button>
        </Group>
        <Group legend="Turnaround time">
          <NumberField
            label="Increase (min)"
            min={0}
            max={240}
            value={form.turnaroundMinutes}
            onChange={(turnaroundMinutes) => set({ turnaroundMinutes })}
          />
          <WindowFields
            problem={problem}
            value={form.turnaroundWindow}
            onChange={(turnaroundWindow) => set({ turnaroundWindow })}
          />
        </Group>
        <Group legend="Recovery rules and solver">
          <NumberField
            label="Maximum delay (min)"
            min={0}
            max={720}
            value={form.maxDelay}
            onChange={(maxDelay) => set({ maxDelay })}
          />
          <NumberField
            label="Time limit (s)"
            min={1}
            max={60}
            value={form.timeLimit}
            onChange={(timeLimit) => set({ timeLimit })}
          />
          <label className="flex h-9 items-center gap-2">
            <input
              type="checkbox"
              className="size-4"
              checked={form.allowCancellation}
              onChange={(event) => set({ allowCancellation: event.target.checked })}
            />
            Allow cancellations
          </label>
        </Group>
        <details className="border-t border-line py-4">
          <summary className="font-medium">Objective weights (hypothetical cost units)</summary>
          <div className="mt-3 flex flex-wrap items-end gap-3">
            {WEIGHT_FIELDS.map(({ key, label, step }) => (
              <NumberField
                key={key}
                label={label}
                min={0}
                max={100_000}
                step={step}
                value={form.weights[key]}
                onChange={(value) => set({ weights: { ...form.weights, [key]: value } })}
              />
            ))}
          </div>
        </details>
        <div className="flex flex-wrap items-center gap-4 border-t border-line pt-4">
          <button type="submit" className="button button-primary">
            <Play size={16} aria-hidden /> Run optimization
          </button>
          <button type="button" className="button" onClick={() => setForm(DEFAULT_FORM)}>
            Reset
          </button>
        </div>
      </fieldset>
      {problems.length > 0 && (
        <div className="mt-4">
          <ErrorNotice title="Check these settings">
            <ul className="list-disc pl-5">
              {problems.map((problem) => (
                <li key={problem}>{problem}</li>
              ))}
            </ul>
          </ErrorNotice>
        </div>
      )}
      {solving && (
        <Loading>Solving. This can take up to {form.timeLimit} s plus setup time.</Loading>
      )}
      {finished && !solving && <LiveSummary />}
    </form>
  );
}

function LiveSummary() {
  const { result } = useScenario();
  if (!result) return null;
  const { stats } = result.optimized;
  return (
    <div role="status" className="mt-4 rounded border border-line bg-plane p-4">
      <SolverBadge status={stats.status} />
      <p className="mt-1">
        {stats.message}
        {stats.objective_value !== null &&
          ` Cost ${formatNumber(stats.objective_value)} units, against ${formatNumber(result.baseline.stats.objective_value)} for the baseline. Solved in ${stats.wall_time_seconds.toFixed(1)} s.`}
      </p>
      {stats.objective_value !== null && (
        <p className="mt-2 flex gap-4">
          <Link className="text-accent underline" href="/results/">
            View optimization results
          </Link>
          <Link className="text-accent underline" href="/flights/">
            View flight schedule
          </Link>
        </p>
      )}
    </div>
  );
}

export function Simulator() {
  const { report, result, error, api } = useScenario();
  return (
    <>
      <PageHeader title="Scenario Simulator">
        Load a precomputed scenario, or define disruptions and solve them with the live backend.
      </PageHeader>
      <div className="space-y-4">
        <ApiNotice api={api} />
        {error && <ErrorNotice title="The request failed">{error}</ErrorNotice>}
        {!report || !result ? (
          !error && <Loading>Loading scenarios…</Loading>
        ) : (
          <div className="grid items-start gap-4 xl:grid-cols-2">
            <Panel
              title="Predefined scenarios"
              note="Each was solved in advance by the same engine the backend uses."
              flush
            >
              <ScenarioPicker entries={report.entries} />
            </Panel>
            <Panel
              title="Live optimization"
              note={api === "online" ? "The backend is ready." : "Needs a running backend."}
            >
              <LiveForm problem={result.problem} entries={report.entries} />
            </Panel>
          </div>
        )}
      </div>
    </>
  );
}
