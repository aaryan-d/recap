import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // TODO: dev proxy placeholder — forward /api to the backend
  // (e.g. server.proxy["/api"] = "http://localhost:8000") once real wiring lands.
});