import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { COLORS } from "../theme";

const PARTICLES = Array.from({ length: 18 }, (_, i) => ({
  id: i,
  x: ((i * 197) % 92) + 4,
  y: ((i * 271) % 88) + 6,
  size: 4 + (i % 5) * 3,
  speed: 0.4 + (i % 4) * 0.25,
  phase: i * 1.1,
  color: i % 3 === 0 ? COLORS.teal : COLORS.amber,
}));

export const AmbientBackdrop: React.FC<{
  tint?: "amber" | "teal" | "danger";
}> = ({ tint = "amber" }) => {
  const frame = useCurrentFrame();
  const pulse = 0.85 + 0.15 * Math.sin(frame * 0.06);
  const glowColor =
    tint === "danger"
      ? "rgba(255, 92, 92, 0.22)"
      : tint === "teal"
        ? "rgba(110, 196, 167, 0.22)"
        : "rgba(242, 177, 102, 0.22)";

  return (
    <AbsoluteFill style={{ pointerEvents: "none", overflow: "hidden" }}>
      {/* Breathing radial spotlight */}
      <div
        style={{
          position: "absolute",
          inset: -120,
          background: `radial-gradient(circle at 50% 35%, ${glowColor} 0%, transparent 62%)`,
          transform: `scale(${pulse})`,
          opacity: 0.9,
        }}
      />

      {/* Floating cinema dust / bokeh */}
      {PARTICLES.map((p) => {
        const yOffset = ((frame * p.speed + p.phase * 30) % 140) - 70;
        const xWobble = Math.sin(frame * 0.03 + p.phase) * 18;
        const opacity = interpolate(
          Math.sin(frame * 0.05 + p.phase),
          [-1, 1],
          [0.12, 0.55]
        );
        return (
          <div
            key={p.id}
            style={{
              position: "absolute",
              left: `${p.x}%`,
              top: `${p.y}%`,
              width: p.size,
              height: p.size,
              borderRadius: "50%",
              backgroundColor: p.color,
              boxShadow: `0 0 ${p.size * 2.5}px ${p.color}`,
              opacity,
              transform: `translate(${xWobble}px, ${-yOffset}px)`,
            }}
          />
        );
      })}

      {/* Subtle cinema vignette */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "radial-gradient(ellipse at center, transparent 48%, rgba(8, 12, 16, 0.72) 100%)",
        }}
      />
    </AbsoluteFill>
  );
};
