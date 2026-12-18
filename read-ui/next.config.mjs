/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // The web app is its own root: the top folder's package.json only holds the `npm run dev` shortcut.
  turbopack: { root: import.meta.dirname },
  // The web app proxies to the WDB API through server route handlers (app/api/*), so the browser
  // never talks cross-origin and wdb_api needs no CORS. The target is WDB_API_URL.
  env: {
    // surfaced only so the health banner can show where it's pointing; the proxy reads it server-side
    WDB_API_URL_PUBLIC: process.env.WDB_API_URL || "http://127.0.0.1:8000",
  },
};

export default nextConfig;
