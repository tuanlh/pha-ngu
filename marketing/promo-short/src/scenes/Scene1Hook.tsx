import React from "react";
import {
  AbsoluteFill,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { AmbientBackdrop } from "../components/AmbientBackdrop";
import { CaptionItem, KineticCaptions } from "../components/KineticCaptions";
import { BODY_FONT, COLORS, DISPLAY_FONT } from "../theme";

const ERROR_BADGES = [
  { text: "🤖 Giọng như robot!", x: 70, y: 420, rot: -6, delay: 8 },
  { text: "😵 Đảo vai vế tùm lum!", x: 470, y: 530, rot: 5, delay: 22 },
  { text: "🔇 Nhạc phim giật cục!", x: 110, y: 650, rot: -3, delay: 38 },
];

export const Scene1Hook: React.FC<{
  captions: CaptionItem[];
  durationFrames: number;
}> = ({ captions, durationFrames }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const zoom = interpolate(frame, [0, durationFrames], [1.02, 1.13], {
    extrapolateRight: "clamp",
  });
  const shakeX = Math.sin(frame * 0.9) * 3.5;
  const shakeY = Math.cos(frame * 1.1) * 2.5;

  const titleSpring = spring({
    frame,
    fps,
    config: { damping: 13, stiffness: 170 },
  });
  const titleY = interpolate(titleSpring, [0, 1], [-50, 0]);

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      <Img
        src={staticFile("illustrations/scene1-frustrated.png")}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          transform: `scale(${zoom}) translate(${shakeX}px, ${shakeY}px)`,
        }}
      />

      {/* Top & bottom gradient scrims for crisp readability */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "linear-gradient(180deg, rgba(10,15,20,0.88) 0%, rgba(10,15,20,0.28) 38%, rgba(10,15,20,0.18) 65%, rgba(10,15,20,0.92) 100%)",
        }}
      />

      <AmbientBackdrop tint="danger" />

      {/* Top kinetic headline */}
      <div
        style={{
          position: "absolute",
          top: 150,
          left: 56,
          right: 56,
          textAlign: "center",
          transform: `translateY(${titleY}px)`,
          opacity: titleSpring,
        }}
      >
        <div
          style={{
            display: "inline-block",
            padding: "8px 22px",
            borderRadius: 999,
            backgroundColor: "rgba(255, 92, 92, 0.2)",
            border: `1.5px solid ${COLORS.danger}`,
            color: "#ffb4b4",
            fontFamily: BODY_FONT,
            fontSize: 24,
            fontWeight: 700,
            letterSpacing: 1.2,
            marginBottom: 18,
            textTransform: "uppercase",
          }}
        >
          Nỗi khổ dân cày phim
        </div>
        <h1
          style={{
            margin: 0,
            fontFamily: DISPLAY_FONT,
            fontSize: 66,
            fontWeight: 700,
            lineHeight: 1.18,
            color: COLORS.ivory,
            textShadow: "0 8px 28px rgba(0,0,0,0.75)",
          }}
        >
          Cày phim Trung mà{" "}
          <span style={{ color: COLORS.danger }}>tuột cảm xúc?</span>
        </h1>
      </div>

      {/* Floating animated error badges */}
      {ERROR_BADGES.map((b, idx) => {
        const pop = spring({
          frame: Math.max(0, frame - b.delay),
          fps,
          config: { damping: 11, stiffness: 200 },
        });
        const floatY = Math.sin(frame * 0.08 + idx * 2) * 8;
        const scale = interpolate(pop, [0, 1], [0.4, 1]);
        return (
          <div
            key={b.text}
            style={{
              position: "absolute",
              left: b.x,
              top: b.y,
              opacity: pop,
              transform: `translateY(${floatY}px) scale(${scale}) rotate(${b.rot}deg)`,
              backgroundColor: "rgba(38, 14, 18, 0.9)",
              border: `2px solid ${COLORS.danger}`,
              boxShadow: `0 10px 26px rgba(0,0,0,0.5), 0 0 22px ${COLORS.dangerGlow}`,
              borderRadius: 18,
              padding: "14px 24px",
              fontFamily: BODY_FONT,
              fontSize: 30,
              fontWeight: 700,
              color: "#ffd6d6",
              whiteSpace: "nowrap",
            }}
          >
            {b.text}
          </div>
        );
      })}

      <KineticCaptions captions={captions} />
    </AbsoluteFill>
  );
};
