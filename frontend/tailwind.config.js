/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        base: {
          950: "#0b0f1a",
          900: "#101627",
          850: "#141b30",
          800: "#1a2238",
          700: "#24304d",
        },
        accent: {
          400: "#5b8cff",
          500: "#3f6ef0",
          600: "#2f56c4",
        },
      },
      fontFamily: {
        mono: ["JetBrains Mono", "Consolas", "monospace"],
      },
    },
  },
  plugins: [],
};
