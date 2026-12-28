import { fileURLToPath } from "node:url"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// Makes one script and one style sheet. The web page, Chrome and Word share
// them, and nothing is loaded from another website.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  build: {
    outDir: "../panel",
    emptyOutDir: false, // index.html is written by hand
    modulePreload: false,
    cssCodeSplit: false, // styles inside the script would break the security policy
    license: { fileName: "licences.md" },
    rolldownOptions: {
      input: "src/main.tsx",
      output: { format: "iife", entryFileNames: "panel.js", assetFileNames: "panel.[ext]" },
    },
  },
})
