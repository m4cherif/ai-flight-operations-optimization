import type { Recommendation } from "@/types/api";

/** Findings with their reasons; each reason states whether it was observed or inferred. */
export function FindingList({ items }: { items: Recommendation[] }) {
  return (
    <ul className="divide-y divide-line">
      {items.map((item) => (
        <li key={`${item.category}-${item.title}`} className="px-4 py-3">
          <p className="font-medium">{item.title}</p>
          <p className="text-muted">{item.detail}</p>
          {item.reasons.length > 0 && (
            <ul className="mt-1.5 space-y-1">
              {item.reasons.map((reason) => (
                <li key={reason.text} className="flex gap-2">
                  <span className="w-16 shrink-0 text-xs leading-5 text-muted">
                    {reason.evidence === "observed" ? "Observed" : "Inferred"}
                  </span>
                  <span>{reason.text}</span>
                </li>
              ))}
            </ul>
          )}
        </li>
      ))}
    </ul>
  );
}
