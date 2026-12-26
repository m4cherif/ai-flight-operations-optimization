import type { Metadata } from "next";
import { Simulator } from "@/features/simulator/Simulator";

export const metadata: Metadata = { title: "Scenario Simulator" };

export default function Page() {
  return <Simulator />;
}
