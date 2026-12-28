import type { NextConfig } from "next";

const config: NextConfig = {
  poweredByHeader: false,
  devIndicators: false,
  outputFileTracingIncludes: {
    "/": [
      "./demo/dashboard.json",
      "./demo/verification-clean.json",
      "./demo/verification-malformed.json",
    ],
  },
  outputFileTracingExcludes: {
    "/": ["./demo/protected.json"],
  },
};
export default config;
