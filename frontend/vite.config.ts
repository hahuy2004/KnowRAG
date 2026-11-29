import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, fileURLToPath(new URL(".", import.meta.url)), "");
  const origin = new URL(process.env.BACKEND_URL ?? env.BACKEND_URL ?? "http://127.0.0.1:8000");
  if (!["http:", "https:"].includes(origin.protocol) ||
      origin.username || origin.password || origin.search || origin.hash || origin.pathname !== "/") {
    throw new Error("Invalid backend origin");
  }
  const proxy = {
    "/api": {
      target: origin.origin,
      changeOrigin: true,
      timeout: 15_000,
      proxyTimeout: 15_000
    }
  };
  const headers = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY"
  };
  return {
    plugins: [react()],
    resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
    server: { host: "127.0.0.1", port: 3000, strictPort: true, headers, proxy },
    preview: { host: "127.0.0.1", port: 3000, strictPort: true, headers, proxy }
  };
});
