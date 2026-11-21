/// <reference types="vitest/config" />
import path from "node:path";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(import.meta.dirname, "src") } },
  // tests only: lib/steps.test.ts reads the backend's mission banks; the dev server keeps Vite's default file access
  ...(process.env.VITEST ? { server: { fs: { allow: [".", "../backend/tests/fixtures"] } } } : {}),
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
