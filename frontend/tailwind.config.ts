import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        cream: {
          50: "#FAF7F2",
          100: "#F2EDE4",
          200: "#E6DFD3",
          300: "#D6CCC0",
          border: "#E2DCCE",
        },
        terracotta: {
          DEFAULT: "#D4603A",
          hover: "#C0522E",
          light: "#F7ECE8",
          dark: "#A83E1E",
        },
        ink: {
          DEFAULT: "#161616",
          light: "#242424",
          lighter: "#383838",
          muted: "#737373",
        }
      },
      fontFamily: {
        playfair: ["var(--font-playfair)", "Playfair Display", "Georgia", "serif"],
        inter: ["var(--font-inter)", "Inter", "sans-serif"],
        mono: ["var(--font-mono)", "JetBrains Mono", "monospace"],
      },
      borderRadius: {
        card: "14px",
      },
      boxShadow: {
        soft: "0 4px 20px -2px rgba(22, 22, 22, 0.05)",
        card: "0 2px 12px -1px rgba(22, 22, 22, 0.04)",
      }
    },
  },
  plugins: [],
};
export default config;
