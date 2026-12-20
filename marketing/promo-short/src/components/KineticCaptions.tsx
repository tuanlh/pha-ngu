import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { BODY_FONT, COLORS } from "../theme";

export interface CaptionItem {
  text: string;
  startFrame: number;
  durationFrames: number;
}

export const KineticCaptions: React.FC<{
  captions: CaptionItem[];
  bottom?: number;
}> = ({ captions, bottom = 230 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const active = captions.find(
    (c) => frame >= c.startFrame && frame < c.startFrame + c.durationFrames
  );

  if (!active) {
    return null;
  }

  const localFrame = frame - active.startFrame;
  const pop = spring({
    frame: localFrame,
    fps,
    config: { damping: 14, stiffness: 220, mass: 0.7 },
  });

  const fadeOut = interpolate(
    localFrame,
    [Math.max(0, active.durationFrames - 5), active.durationFrames],
    [1, 0],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  const scale = interpolate(pop, [0, 1], [0.88, 1]);
  const translateY = interpolate(pop, [0, 1], [14, 0]);

  return (
    <div
      style={{
        position: "absolute",
        left: 60,
        right: 60,
        bottom,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
        zIndex: 50,
      }}
    >
      <div
        style={{
          backgroundColor: "rgba(12, 18, 24, 0.86)",
          border: `2px solid ${COLORS.amber}`,
          boxShadow: `0 12px 36px rgba(0,0,0,0.55), 0 0 24px ${COLORS.amberGlow}`,
          borderRadius: 24,
          padding: "18px 34px",
          maxWidth: 920,
          textAlign: "center",
          transform: `translateY(${translateY}px) scale(${scale})`,
          opacity: fadeOut,
          backdropFilter: "blur(10px)",
        }}
      >
        <span
          style={{
            fontFamily: BODY_FONT,
            fontSize: 40,
            fontWeight: 700,
            lineHeight: 1.32,
            color: COLORS.ivory,
            textShadow: "0 2px 8px rgba(0,0,0,0.6)",
          }}
        >
          {active.text}
        </span>
      </div>
    </div>
  );
};
