import { readFileSync } from "node:fs";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

/** The fonts' licence (SIL OFL) goes with them. */
function fontLicences(): Plugin {
  return {
    name: "pernocta-font-licences",
    generateBundle() {
      for (const font of ["plex-sans", "plex-mono"]) {
        this.emitFile({
          type: "asset",
          fileName: `assets/LICENSE-IBM-${font}.txt`,
          source: readFileSync(`node_modules/@ibm/${font}/LICENSE.txt`, "utf8"),
        });
      }
    },
  };
}

// `pernocta serve`, which `npm run dev` proxies the API to (ADR 0024 §8).
const server = process.env["PERNOCTA_SERVER"] ?? "http://127.0.0.1:8080";

export default defineConfig({
  base: "/app/",
  plugins: [svelte(), fontLicences()],
  build: {
    target: "baseline-widely-available",
    assetsInlineLimit: 0, // fonts stay files, cached apart from the code
  },
  server: {
    proxy: {
      "/api": {
        target: server,
        changeOrigin: true, // Host: the server's own
        configure(proxy) {
          // The page comes from Vite's port; to the server, it is its own page.
          proxy.on("proxyReq", (request) => {
            if (request.getHeader("origin") !== undefined) request.setHeader("origin", server);
          });
        },
      },
    },
  },
  test: {
    include: ["tests/unit/**/*.test.ts"],
    environment: "node",
  },
});
