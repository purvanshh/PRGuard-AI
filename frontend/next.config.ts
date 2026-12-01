import type { NextConfig } from "next";

// Static export: Vercel serves the built `out/` folder as plain files.
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  poweredByHeader: false,
};

export default nextConfig;
