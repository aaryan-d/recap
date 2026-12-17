import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // Dev proxy: forward /api to the backend (uvicorn on :8000).
  server: {
    proxy: {
      "/api": "http://localhost:8000",
    },
  },
});
