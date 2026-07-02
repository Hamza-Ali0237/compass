import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Compile to a static export (out/) so the FastAPI backend can serve the
  // frontend from its own origin in the single-container deployment. The app
  // is fully client-rendered and talks to the API over fetch, so it needs no
  // Next.js server at runtime.
  output: "export",
};

export default nextConfig;
