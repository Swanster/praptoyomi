/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Cloudflare Pages does not run Next.js's built-in image optimizer.
  // Our thumbnails are already proxied through the backend, so disabling
  // optimization is safe and avoids a runtime error.
  images: { unoptimized: true, remotePatterns: [{ protocol: 'https', hostname: '**' }] },
  async rewrites() {
    // Browser always uses same-origin /api/... URLs. Next.js forwards
    // them to the FastAPI backend. In Docker compose, 'backend' is the
    // service name. For non-Docker local dev, set
    // BACKEND_URL=http://localhost:8000. For Cloudflare Pages, set
    // BACKEND_URL=https://<tunnel-domain> at deploy time (the build
    // embeds it as a static rewrite destination).
    const dest = process.env.BACKEND_URL ?? 'http://backend:8000';
    return [{ source: '/api/:path*', destination: `${dest}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: '/:path*',
        headers: [
          { key: 'X-Content-Type-Options', value: 'nosniff' },
          { key: 'X-Frame-Options', value: 'DENY' },
          { key: 'Referrer-Policy', value: 'strict-origin-when-cross-origin' },
        ],
      },
    ];
  },
};
export default nextConfig;
