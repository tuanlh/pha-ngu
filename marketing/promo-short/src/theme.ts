import { loadFont as loadBodyFont } from "@remotion/google-fonts/BeVietnamPro";
import { loadFont as loadDisplayFont } from "@remotion/google-fonts/Fraunces";

export const { fontFamily: BODY_FONT } = loadBodyFont("normal", {
  weights: ["400", "500", "600", "700", "800"],
  subsets: ["vietnamese", "latin"],
});

export const { fontFamily: DISPLAY_FONT } = loadDisplayFont("normal", {
  weights: ["600", "700", "800"],
  subsets: ["vietnamese", "latin"],
});

export const COLORS = {
  bg: "#0f161d",
  surface: "#162029",
  surfaceGlass: "rgba(22, 32, 41, 0.82)",
  border: "#283847",
  text: "#d2dde6",
  ivory: "#f4e6c8",
  muted: "#8b9ca9",
  amber: "#f2b166",
  amberGlow: "rgba(242, 177, 102, 0.32)",
  teal: "#6ec4a7",
  tealGlow: "rgba(110, 196, 167, 0.28)",
  danger: "#ff5c5c",
  dangerGlow: "rgba(255, 92, 92, 0.28)",
} as const;
