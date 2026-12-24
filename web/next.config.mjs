export default {
  experimental: { proxyClientMaxBodySize: '260mb', proxyTimeout: 300000 },
  devIndicators: false,
  async rewrites() {
    const api = process.env.API_URL || 'http://127.0.0.1:8000'
    return [{ source: '/api/:path*', destination: api + '/:path*' }]
  }
}
