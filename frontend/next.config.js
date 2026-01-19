/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',
  experimental: {
    // Enable modern features
    optimizePackageImports: ['react-markdown', 'remark-gfm']
  }
};

module.exports = nextConfig;
