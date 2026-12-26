import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AppShell } from "@/components/AppShell";
import { ScenarioProvider } from "@/features/scenario/ScenarioProvider";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "AI Flight Operations Optimization",
    template: "%s | AI Flight Operations Optimization",
  },
  description:
    "Airline disruption recovery with constraint programming, evaluated on a synthetic single-hub schedule.",
  authors: [{ name: "Mohamed Cherif", url: "https://github.com/m4cherif" }],
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <ScenarioProvider>
          <AppShell>{children}</AppShell>
        </ScenarioProvider>
      </body>
    </html>
  );
}
