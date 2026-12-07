import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  // Type errors MUST fail the build: shipping a type-unsafe production
  // bundle hid real crashes (missing NextResponse imports) in the past.
  reactStrictMode: true,
};

export default nextConfig;
