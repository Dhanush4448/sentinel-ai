import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}"
  ],
  theme: {
    extend: {
      colors: {
        background: "#0b0f17",
        surface: "#111827",
        border: "#1f2937",
        foreground: "#e5e7eb",
        muted: "#9ca3af",
        primary: "#22c55e",
        danger: "#ef4444",
        warning: "#f59e0b"
      }
    }
  },
  plugins: []
};

export default config;
