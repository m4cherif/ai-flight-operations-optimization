import type { Metadata } from "next";
import { Flights } from "@/features/flights/Flights";

export const metadata: Metadata = { title: "Flight Scheduling" };

export default function Page() {
  return <Flights />;
}
