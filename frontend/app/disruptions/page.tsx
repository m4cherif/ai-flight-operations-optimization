import type { Metadata } from "next";
import { Disruptions } from "@/features/disruptions/Disruptions";

export const metadata: Metadata = { title: "Disruption Management" };

export default function Page() {
  return <Disruptions />;
}
