/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
  reactStrictMode: true,
  // This workstation has a ~5.9 GB commit limit; compiling in the main process
  // instead of a second webpack worker keeps the build under it.
  experimental: { webpackBuildWorker: false },
};

export default nextConfig;
