// Baut die Oberfläche nach ../frontend. FastAPI liefert sie unter /static aus, Node braucht man nur zum Entwickeln.
import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";

const server = "http://localhost:8000";

export default defineConfig({
  plugins: [svelte()],
  base: "/static/",
  build: { outDir: "../frontend", emptyOutDir: true, chunkSizeWarningLimit: 1200 },
  // npm run dev: Oberfläche mit Sofort-Neuladen, Daten kommen vom laufenden Python-Server
  server: { port: 5173, proxy: { "/api": server, "/widgets": server, "/docs": server, "/openapi.json": server } },
});
