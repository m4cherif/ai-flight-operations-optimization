import type { Metadata } from "next";
import { Resources } from "@/features/resources/Resources";

export const metadata: Metadata = { title: "Resource Allocation" };

export default function Page() {
  return <Resources />;
}
