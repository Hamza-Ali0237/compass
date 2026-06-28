import localFont from "next/font/local";

/**
 * Struoware's Direction A type system, self-hosted (no external font
 * requests). Clash Display and Switzer from Fontshare, JetBrains Mono
 * variable from Fontsource. Kept identical to the main site so Compass
 * reads as the same studio.
 */

// Display — forged, structural. Headlines only.
export const clashDisplay = localFont({
  src: [
    { path: "./fonts/ClashDisplay-Medium.woff2", weight: "500", style: "normal" },
    { path: "./fonts/ClashDisplay-Semibold.woff2", weight: "600", style: "normal" },
  ],
  variable: "--font-clash-display",
  display: "swap",
  preload: true,
  fallback: ["ui-sans-serif", "system-ui", "sans-serif"],
});

// Body / UI — neutral Swiss-grotesk legibility.
export const switzer = localFont({
  src: [
    { path: "./fonts/Switzer-Regular.woff2", weight: "400", style: "normal" },
    { path: "./fonts/Switzer-Medium.woff2", weight: "500", style: "normal" },
    { path: "./fonts/Switzer-Semibold.woff2", weight: "600", style: "normal" },
  ],
  variable: "--font-switzer",
  display: "swap",
  preload: true,
  fallback: ["ui-sans-serif", "system-ui", "sans-serif"],
});

// Mono — the engineering voice: eyebrows, labels, metrics.
export const jetbrainsMono = localFont({
  src: [{ path: "./fonts/JetBrainsMono-Variable.woff2", weight: "400 700", style: "normal" }],
  variable: "--font-jetbrains-mono",
  display: "swap",
  preload: false,
  fallback: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
});
