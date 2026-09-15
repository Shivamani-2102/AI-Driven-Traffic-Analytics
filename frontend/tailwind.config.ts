import type { Config } from "tailwindcss";
export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: { extend: { colors: {
    navy: "#0a1128", panel: "#101a3d", cyan: "#22d3ee", accent: "#7c3aed",
  }}},
  plugins: [],
};
