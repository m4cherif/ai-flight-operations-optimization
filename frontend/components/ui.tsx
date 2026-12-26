import {
  Ban,
  CircleCheck,
  CircleHelp,
  Clock,
  ClockAlert,
  LoaderCircle,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { STATUS_LABEL, type FlightStatus } from "@/lib/transform";
import type { SolveStatus } from "@/types/api";

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-5">
      <h1 className="text-xl font-semibold">{title}</h1>
      {children && <div className="mt-1 max-w-3xl text-muted">{children}</div>}
    </div>
  );
}

export function Panel({
  title,
  note,
  actions,
  flush = false,
  children,
}: {
  title: string;
  note?: ReactNode;
  actions?: ReactNode;
  /** Remove body padding, for tables and timelines. */
  flush?: boolean;
  children: ReactNode;
}) {
  return (
    <section className="min-w-0 rounded border border-line bg-surface">
      <div className="flex flex-wrap items-start justify-between gap-3 px-4 pt-3.5 pb-3">
        <div className="min-w-0">
          <h2 className="font-semibold">{title}</h2>
          {note && <p className="mt-0.5 text-xs text-muted">{note}</p>}
        </div>
        {actions}
      </div>
      <div className={flush ? "border-t border-line" : "px-4 pb-4"}>{children}</div>
    </section>
  );
}

export const STATUS_STYLE: Record<FlightStatus, { color: string; icon: LucideIcon }> = {
  on_time: { color: "var(--color-good)", icon: CircleCheck },
  delayed: { color: "var(--color-warning)", icon: Clock },
  late: { color: "var(--color-serious)", icon: ClockAlert },
  cancelled: { color: "var(--color-critical)", icon: Ban },
};

export function StatusBadge({ status }: { status: FlightStatus }) {
  const { color, icon: Icon } = STATUS_STYLE[status];
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <Icon size={15} aria-hidden style={{ color }} />
      {STATUS_LABEL[status]}
    </span>
  );
}

const SOLVER_STYLE: Record<SolveStatus, { icon: LucideIcon; color: string; label: string }> = {
  OPTIMAL: { icon: CircleCheck, color: "var(--color-good)", label: "Optimal" },
  FEASIBLE: { icon: Clock, color: "var(--color-serious)", label: "Feasible, not proven optimal" },
  INFEASIBLE: { icon: Ban, color: "var(--color-critical)", label: "Infeasible" },
  UNKNOWN: { icon: CircleHelp, color: "var(--color-critical)", label: "Unknown" },
  MODEL_INVALID: { icon: TriangleAlert, color: "var(--color-critical)", label: "Model invalid" },
};

export function SolverBadge({ status }: { status: SolveStatus }) {
  const { icon: Icon, color, label } = SOLVER_STYLE[status];
  return (
    <span className="inline-flex items-center gap-1.5 font-medium">
      <Icon size={16} aria-hidden style={{ color }} className="shrink-0" />
      {label}
    </span>
  );
}

export function ErrorNotice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div role="alert" className="flex gap-3 rounded border border-critical/50 bg-surface p-4">
      <TriangleAlert size={18} aria-hidden className="mt-0.5 shrink-0 text-critical" />
      <div>
        <p className="font-semibold">{title}</p>
        <div className="mt-0.5 text-muted">{children}</div>
      </div>
    </div>
  );
}

export function Loading({ children }: { children: ReactNode }) {
  return (
    <p role="status" className="flex items-center gap-2 py-10 text-muted">
      <LoaderCircle size={18} aria-hidden className="animate-spin motion-reduce:animate-none" />
      {children}
    </p>
  );
}

export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded border border-[#b8c1cc]">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className={`h-[34px] px-3 first:rounded-l-[3px] last:rounded-r-[3px] ${
            option.value === value
              ? "bg-accent font-medium text-white"
              : "bg-surface hover:bg-plane"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
