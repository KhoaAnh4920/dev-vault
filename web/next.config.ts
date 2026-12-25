import type { NextConfig } from "next";

const workerUrl = process.env.WORKER_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  images: { unoptimized: true },
  experimental: { proxyClientMaxBodySize: "13mb" },
  async headers() {
    return [{ source: "/:path*", headers: [{ key: "X-Robots-Tag", value: "noindex, nofollow" }] }];
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${workerUrl}/api/:path*` },
      { source: "/media/:path*", destination: `${workerUrl}/media/:path*` },
    ];
  },
};

export default nextConfig;
