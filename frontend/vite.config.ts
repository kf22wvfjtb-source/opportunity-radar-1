import path from "path"
import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"
import tailwindcss from "@tailwindcss/vite"
import { vitePrerenderPlugin } from "vite-prerender-plugin"

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    vitePrerenderPlugin({
      prerenderScript: path.resolve(__dirname, "./src/prerender.tsx"),
      renderTarget: "#root",
    }),
    // Force exit after build — prerender plugin / i18next keeps Node.js handles alive
    {
      name: "force-exit-after-build",
      closeBundle() {
        setTimeout(() => process.exit(0), 3000);
      },
    },
  ],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
})
