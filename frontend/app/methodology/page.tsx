import type { Metadata } from "next";
import { Methodology } from "@/features/methodology/Methodology";

export const metadata: Metadata = { title: "Data & Methodology" };

export default function Page() {
  return <Methodology />;
}
