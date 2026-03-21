/**
 * Prerender script for vite-prerender-plugin.
 * This file is executed in Node.js at build time to generate static HTML
 * for the landing page (route "/").
 *
 * It is NOT included in the client bundle — only in the prerender bundle.
 */

// ---------------------------------------------------------------------------
// 1. Set up browser-like globals BEFORE any React / i18n imports that may
//    reference `window`, `document`, or `localStorage` at module load time.
// ---------------------------------------------------------------------------

// Make `window` available so i18n's `getInitialLanguage()` can check
// `window.__PRERENDER_INJECTED` and so that any guard `typeof window !== "undefined"`
// evaluates to true (letting us reach our injected flag).
if (typeof window === "undefined") {
  // @ts-ignore – intentional globalThis polyfill for SSR
  globalThis.window = globalThis;
}

// Inject the prerender flag so `getInitialLanguage()` returns "zh".
// @ts-ignore
globalThis.__PRERENDER_INJECTED = { lang: "zh" };
// Also set it on window (same object after the above assignment).
if (typeof window !== "undefined") {
  // @ts-ignore
  window.__PRERENDER_INJECTED = { lang: "zh" };
}

// Minimal localStorage shim — only getItem/setItem/removeItem are needed.
if (typeof localStorage === "undefined") {
  const store: Record<string, string> = {};
  // @ts-ignore
  globalThis.localStorage = {
    getItem: (k: string) => store[k] ?? null,
    setItem: (k: string, v: string) => { store[k] = v; },
    removeItem: (k: string) => { delete store[k]; },
  };
}

// Minimal document shim — only addEventListener is called at module scope.
if (typeof document === "undefined") {
  const docShim = {
    addEventListener: () => {},
    removeEventListener: () => {},
    createElement: () => ({}),
    documentElement: { classList: { add: () => {}, remove: () => {}, contains: () => false } },
    getElementById: () => null,
    querySelector: () => null,
  } as unknown as Document;
  // @ts-ignore
  globalThis.document = docShim;
}

// navigator shim — used by i18n fallback path
if (typeof navigator === "undefined") {
  // @ts-ignore
  globalThis.navigator = { language: "zh-CN" };
}

// ---------------------------------------------------------------------------
// 2. Now we can safely import React and our components.
// ---------------------------------------------------------------------------

import { renderToString } from "react-dom/server";
import { createElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { I18nextProvider } from "react-i18next";
import i18n from "./i18n/index";
import Landing from "./pages/Landing";

// ---------------------------------------------------------------------------
// 3. Export the `prerender` function required by vite-prerender-plugin.
//    The plugin calls prerender({ url, ssr }) and expects { html, head? }.
// ---------------------------------------------------------------------------

export async function prerender(_data: { url: string; ssr: boolean }) {
  // Ensure i18n is set to Chinese for the prerendered output.
  if (i18n.language !== "zh") {
    await i18n.changeLanguage("zh");
  }

  const html = renderToString(
    createElement(
      MemoryRouter,
      { initialEntries: ["/"] },
      createElement(
        I18nextProvider,
        { i18n },
        createElement(Landing)
      )
    )
  );

  return {
    html,
    head: {
      lang: "zh",
    },
  };
}
