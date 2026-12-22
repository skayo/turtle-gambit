import { defineConfig } from "vite";

// Where the control server serves the built page. If this were only the address,
// Vite would change the Host header, and the control server would take this page
// for another website.
const controlServer = { target: "http://localhost:8879" };

export default defineConfig({
  server: {
    proxy: {
      "/live": { ...controlServer, ws: true },
      "/turtles": controlServer,
      "/answers": controlServer,
      "/requests": controlServer,
    },
  },
});
