import type { Config } from "tailwindcss";

export default {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        border: "var(--sw-line)",
        background: "var(--sw-bg)",
        foreground: "var(--sw-text)",
        primary: "var(--sw-blue)",
      },
    },
  },
  plugins: [],
} satisfies Config;
