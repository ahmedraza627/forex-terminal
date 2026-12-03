import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        desk: {
          bg: "#07080a",
          panel: "#0c0e12",
          raised: "#11141a",
          line: "#1c2129",
          soft: "#232935",
          text: "#e7eaf1",
          muted: "#8b93a5",
          dim: "#5d6577",
        },
        long: "#34d399",
        short: "#fb5d7d",
        warn: "#f5b544",
        info: "#5cc8ff",
      },
      fontFamily: {
        sans: [
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
        mono: [
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Consolas",
          "Liberation Mono",
          "monospace",
        ],
      },
      fontSize: {
        "2xs": ["10px", { lineHeight: "14px", letterSpacing: "0.04em" }],
      },
      boxShadow: {
        panel: "0 1px 0 0 rgba(255,255,255,0.03) inset, 0 18px 40px -32px rgba(0,0,0,0.9)",
      },
    },
  },
  plugins: [],
};

export default config;
