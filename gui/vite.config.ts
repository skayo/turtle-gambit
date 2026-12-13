import { defineConfig } from "vite";

export default defineConfig({
  server: {
    // The control server's own port for the page, which serves the built one.
    proxy: { "/live": "http://localhost:8879" },
  },
});
