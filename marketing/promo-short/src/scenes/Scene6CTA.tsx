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

export const Scene6CTA: React.FC<{
  captions: CaptionItem[];
}> = ({ captions }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const logoSpring = spring({
    frame,
    fps,
    config: { damping: 12, stiffness: 160 },
  });
  const textSpring = spring({
    frame: Math.max(0, frame - 8),
    fps,
    config: { damping: 14, stiffness: 170 },
  });
  const ctaSpring = spring({
    frame: Math.max(0, frame - 18),
    fps,
    config: { damping: 12, stiffness: 180 },
  });

  const ctaPulse = 1 + 0.04 * Math.sin(frame * 0.18);
  const ringRotate = frame * 0.8;

  return (
    <AbsoluteFill
      style={{
        background: "radial-gradient(circle at 50% 42%, #1d2b38 0%, #0b1117 75%)",
        overflow: "hidden",
      }}
    >
      <AmbientBackdrop tint="amber" />

      {/* Center Brand Showcase */}
      <div
        style={{
          position: "absolute",
          top: 300,
          left: 64,
          right: 64,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          textAlign: "center",
        }}
      >
        {/* Glowing Logo Ring */}
        <div
          style={{
            position: "relative",
            width: 240,
            height: 240,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            marginBottom: 38,
            transform: `scale(${interpolate(logoSpring, [0, 1], [0.5, 1])})`,
            opacity: logoSpring,
          }}
        >
          <div
            style={{
              position: "absolute",
              inset: -14,
              borderRadius: "50%",
              border: `3px dashed ${COLORS.amber}`,
              opacity: 0.55,
              transform: `rotate(${ringRotate}deg)`,
            }}
          />
          <div
            style={{
              position: "absolute",
              inset: 0,
              borderRadius: "50%",
              boxShadow: `0 0 70px ${COLORS.amberGlow}`,
            }}
          />
          <Img
            src={staticFile("app/pha-ngu-icon.png")}
            style={{
              width: 148,
              height: 148,
              borderRadius: 32,
              objectFit: "contain",
            }}
          />
        </div>

        {/* Display Title */}
        <div
          style={{
            opacity: textSpring,
            transform: `translateY(${interpolate(textSpring, [0, 1], [30, 0])}px)`,
          }}
        >
          <h1
            style={{
              margin: 0,
              fontFamily: DISPLAY_FONT,
              fontSize: 96,
              fontWeight: 700,
              color: COLORS.ivory,
              letterSpacing: -1,
              textShadow: "0 8px 32px rgba(0,0,0,0.65)",
            }}
          >
            Phá Ngữ
          </h1>
          <p
            style={{
              margin: "18px 0 0",
              fontFamily: BODY_FONT,
              fontSize: 34,
              fontWeight: 600,
              color: COLORS.amber,
              lineHeight: 1.35,
            }}
          >
            Phá rào ngôn ngữ, trọn vẹn thước phim
          </p>
        </div>

        {/* Pulsing CTA Pill */}
        <div
          style={{
            marginTop: 58,
            opacity: ctaSpring,
            transform: `scale(${interpolate(ctaSpring, [0, 1], [0.8, 1]) * ctaPulse})`,
          }}
        >
          <div
            style={{
              padding: "24px 52px",
              borderRadius: 999,
              background: `linear-gradient(135deg, ${COLORS.amber} 0%, #ffd296 100%)`,
              color: "#11181f",
              fontFamily: BODY_FONT,
              fontSize: 36,
              fontWeight: 800,
              boxShadow: `0 16px 42px rgba(0,0,0,0.55), 0 0 38px ${COLORS.amberGlow}`,
            }}
          >
            ⬇️ Tải miễn phí cho Windows
          </div>
        </div>

        {/* Repo Badge */}
        <div
          style={{
            marginTop: 28,
            opacity: ctaSpring,
            padding: "12px 28px",
            borderRadius: 999,
            backgroundColor: "rgba(22, 32, 41, 0.85)",
            border: `1.5px solid ${COLORS.border}`,
            fontFamily: BODY_FONT,
            fontSize: 25,
            fontWeight: 600,
            color: COLORS.text,
          }}
        >
          github.com/tuanlh/pha-ngu
        </div>
      </div>

      <KineticCaptions captions={captions} bottom={200} />
    </AbsoluteFill>
  );
};
