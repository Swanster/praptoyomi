/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  images: { remotePatterns: [{ protocol: 'https', hostname: '**' }] },
  async rewrites() {
    // Browser always uses same-origin /api/... URLs. Next.js forwards
    // them to the FastAPI container. In Docker compose, 'backend' is the
    // service name. For non-Docker local dev, set
    // BACKEND_URL=http://localhost:8000 and use {BACKEND_URL}/api/:path*
    // by replacing the destination string below.
    const dest = process.env.BACKEND_URL ?? 'http://backend:8000';
    return [{ source: '/api/:path*', destination: `${dest}/api/:path*` }];
  },
};
export default nextConfig;
