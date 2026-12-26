"use client";

import {
  ChartColumn,
  CalendarClock,
  FileText,
  LayoutDashboard,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Plane,
  SlidersHorizontal,
  TriangleAlert,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { ScenarioBar } from "@/components/ScenarioBar";

const PAGES = [
  { href: "/", label: "Operations Overview", icon: LayoutDashboard },
  { href: "/flights/", label: "Flight Scheduling", icon: CalendarClock },
  { href: "/disruptions/", label: "Disruption Management", icon: TriangleAlert },
  { href: "/resources/", label: "Resource Allocation", icon: Plane },
  { href: "/simulator/", label: "Scenario Simulator", icon: SlidersHorizontal },
  { href: "/results/", label: "Optimization Results", icon: ChartColumn },
  { href: "/methodology/", label: "Data & Methodology", icon: FileText },
];

function normalize(path: string): string {
  return path.endsWith("/") ? path : `${path}/`;
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = normalize(usePathname());
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);

  return (
    <div className="flex min-h-screen">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:fixed focus:z-50 focus:bg-surface focus:p-3"
      >
        Skip to content
      </a>
      {open && (
        <button
          type="button"
          aria-label="Close navigation"
          className="fixed inset-0 z-30 bg-black/40 lg:hidden"
          onClick={() => setOpen(false)}
        />
      )}
      <aside
        id="navigation"
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-rail text-slate-200 lg:sticky lg:top-0 lg:h-screen lg:shrink-0 ${
          open ? "visible" : "invisible -translate-x-full"
        } lg:visible lg:translate-x-0 ${collapsed ? "lg:w-16" : "lg:w-64"}`}
      >
        <div className={`px-4 py-5 ${collapsed ? "lg:hidden" : ""}`}>
          <p className="text-base leading-snug font-semibold text-white">
            AI Flight Operations Optimization
          </p>
          <p className="mt-1.5 text-xs leading-relaxed text-slate-400">
            Intelligent Airline Operations Planning and Disruption Recovery
          </p>
        </div>
        <nav aria-label="Main" className={`flex-1 overflow-y-auto px-2 ${collapsed ? "lg:pt-5" : ""}`}>
          <ul className="space-y-0.5">
            {PAGES.map(({ href, label, icon: Icon }) => {
              const active = pathname === href;
              return (
                <li key={href}>
                  <Link
                    href={href}
                    title={label}
                    prefetch={false}
                    aria-current={active ? "page" : undefined}
                    onClick={() => setOpen(false)}
                    className={`flex h-10 items-center gap-3 rounded px-3 ${
                      active
                        ? "bg-white/12 font-medium text-white"
                        : "text-slate-300 hover:bg-white/6 hover:text-white"
                    } ${collapsed ? "lg:justify-center lg:px-0" : ""}`}
                  >
                    <Icon size={18} aria-hidden className="shrink-0" />
                    <span className={collapsed ? "lg:sr-only" : ""}>{label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
        <button
          type="button"
          onClick={() => setCollapsed(!collapsed)}
          className={`m-2 hidden h-10 items-center gap-3 rounded px-3 text-slate-400 hover:bg-white/6 hover:text-white lg:flex ${
            collapsed ? "justify-center px-0" : ""
          }`}
        >
          {collapsed ? <PanelLeftOpen size={18} aria-hidden /> : <PanelLeftClose size={18} aria-hidden />}
          <span className={collapsed ? "sr-only" : ""}>
            {collapsed ? "Expand sidebar" : "Collapse sidebar"}
          </span>
        </button>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-line bg-surface px-4 py-2.5 lg:px-6">
          <button
            type="button"
            className="button !px-2.5 lg:hidden"
            aria-label={open ? "Close navigation" : "Open navigation"}
            aria-expanded={open}
            aria-controls="navigation"
            onClick={() => setOpen(!open)}
          >
            {open ? <X size={18} aria-hidden /> : <Menu size={18} aria-hidden />}
          </button>
          <ScenarioBar />
        </header>
        <main id="content" className="mx-auto w-full max-w-[1500px] flex-1 px-4 py-6 lg:px-6">
          {children}
        </main>
        <footer className="flex flex-wrap gap-x-6 gap-y-1 border-t border-line px-4 py-4 text-xs text-muted lg:px-6">
          <span>
            Developed by Mohamed Cherif ·{" "}
            <a className="text-accent underline" href="https://github.com/m4cherif">
              github.com/m4cherif
            </a>
          </span>
          <span>Synthetic data. Research prototype, not for operational or dispatch use.</span>
        </footer>
      </div>
    </div>
  );
}
