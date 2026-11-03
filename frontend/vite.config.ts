import { timingSafeEqual } from "node:crypto";
import type { IncomingMessage, ServerResponse } from "node:http";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

// API_URL points the dev server at a different backend (a test instance, or a container).
const apiUrl = process.env.API_URL ?? "http://localhost:8000";

/**
 * Shared-password gate for temporary testing links (e.g. a Cloudflare tunnel to this machine).
 * Off unless ACCESS_PASSWORD is set; covers the pages and the proxied /api calls alike.
 */
const ADMIN_ONLY = /^\/api\/(settings\/|calendar\/)/;

function accessPassword(): Plugin | null {
  const password = process.env.ACCESS_PASSWORD;
  if (!password) return null;
  const expected = Buffer.from("Basic " + Buffer.from(`${process.env.ACCESS_USER ?? "recruiter"}:${password}`).toString("base64"));
  const gate = (req: IncomingMessage, res: ServerResponse, next: () => void) => {
    const given = Buffer.from(req.headers.authorization ?? "");
    if (!(given.length === expected.length && timingSafeEqual(given, expected))) {
      res.statusCode = 401;
      res.setHeader("WWW-Authenticate", 'Basic realm="RMS recruiter testing", charset="UTF-8"');
      return res.end("Sign-in required");
    }
    // Testers use the app; API keys and the Google connection stay managed on the host computer.
    if (ADMIN_ONLY.test(req.url ?? "") && req.method !== "GET" || (req.url ?? "").startsWith("/api/calendar/auth-url")) {
      res.statusCode = 403;
      res.setHeader("Content-Type", "application/json");
      return res.end(JSON.stringify({ detail: "Settings can only be changed on the host computer." }));
    }
    next();
  };
  return {
    name: "rms-access-password",
    // Registered before Vite's own middlewares, so it runs ahead of static files and the /api proxy.
    configureServer: (server) => { server.middlewares.use(gate); },
    configurePreviewServer: (server) => { server.middlewares.use(gate); },
  };
}

export default defineConfig({
  plugins: [react(), accessPassword()],
  server: {
    port: Number(process.env.PORT ?? 5173),
    proxy: { "/api": apiUrl },
  },
  // `vite preview` serves the production build (used for the temporary testing link).
  preview: {
    port: Number(process.env.PORT ?? 4173),
    proxy: { "/api": { target: apiUrl, timeout: 180_000, proxyTimeout: 180_000 } },
  },
});
