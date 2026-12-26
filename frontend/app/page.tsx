import type { Metadata } from "next";
import { Overview } from "@/features/overview/Overview";

export const metadata: Metadata = { title: "Operations Overview" };

export default function Page() {
  return <Overview />;
}
