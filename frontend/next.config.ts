import type { NextConfig } from "next";
const config: NextConfig = {
  devIndicators: false,
  output: process.env.NEXT_STANDALONE === "1" ? "standalone" : undefined,
  outputFileTracingRoot: process.cwd(),
};
export default config;
