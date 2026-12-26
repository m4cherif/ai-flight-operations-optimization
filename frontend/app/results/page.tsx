import type { Metadata } from "next";
import { Results } from "@/features/results/Results";

export const metadata: Metadata = { title: "Optimization Results" };

export default function Page() {
  return <Results />;
}
