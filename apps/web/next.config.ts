import type { NextConfig } from "next";

// Where the FastAPI backend listens. The browser never sees this: it calls /api/... on the web
// origin and Next forwards the request (see README, "Same-origin API").
const apiUrl = (process.env.API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    return {
      beforeFiles: [],
      afterFiles: [],
      // "fallback" so that a route handler under src/app/api wins over the proxy, including
      // dynamic ones. The chat's streaming endpoint relies on this.
      fallback: [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }],
    };
  },
  async redirects() {
    return [{ source: "/", destination: "/projects", permanent: false }];
  },
};

export default nextConfig;
