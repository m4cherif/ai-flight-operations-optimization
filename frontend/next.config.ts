import type { NextConfig } from "next";

// A static export: `out/` can be served by any static host, without Node or Python.
const config: NextConfig = {
  output: "export",
  trailingSlash: true,
  turbopack: { root: import.meta.dirname },
};

export default config;
