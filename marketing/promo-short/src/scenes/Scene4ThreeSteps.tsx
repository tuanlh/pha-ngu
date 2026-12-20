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

const STEPS = [
  {
    num: "1",
    label: "Thả phim vào",
    img: "app/01-chon-phim.png",
    color: COLORS.amber,
  },
  {
    num: "2",
    label: "Chọn 25 giọng Việt",
    img: "app/02-giong-doc.png",
    color: COLORS.teal,
  },
  {
    num: "3",
    label: "Bấm nút & nhận phim",
    img: "app/05-ket-qua.png",
    color: COLORS.amber,
  },
];

const VOICE_CHIPS = ["Thục Đoan", "Hải Đăng", "Mai Anh", "Minh Đức", "Ngọc Huyền"];

export const Scene4ThreeSteps: React.FC<{
  captions: CaptionItem[];
  durationFrames: number;
}> = ({ captions, durationFrames }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const segLen = Math.floor(durationFrames / 3);
  const activeIdx = Math.min(2, Math.floor(frame / segLen));
  const localFrame = frame - activeIdx * segLen;

  const cardSpring = spring({
    frame: localFrame,
    fps,
    config: { damping: 14, stiffness: 170 },
  });

  const tiltY = interpolate(
    Math.sin(frame * 0.05),
    [-1, 1],
    [-4, 4]
  );
  const scale = interpolate(cardSpring, [0, 1], [0.92, 1]);

  // Animated click ripple in Step 3
  const clickPhase = activeIdx === 2 ? Math.max(0, localFrame - 16) : 0;
  const rippleScale = interpolate(clickPhase, [0, 22], [0.3, 2.2], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const rippleOpacity = interpolate(clickPhase, [0, 22], [0.9, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill
      style={{
        background: "linear-gradient(175deg, #0d151d 0%, #152431 55%, #0c131a 100%)",
        overflow: "hidden",
      }}
    >
      <AmbientBackdrop tint={activeIdx === 1 ? "teal" : "amber"} />

      {/* Title */}
      <div
        style={{
          position: "absolute",
          top: 135,
          left: 56,
          right: 56,
          textAlign: "center",
        }}
      >
        <div
          style={{
            display: "inline-block",
            padding: "8px 22px",
            borderRadius: 999,
            backgroundColor: "rgba(242, 177, 102, 0.16)",
            border: `1.5px solid ${COLORS.amber}`,
            color: COLORS.amber,
            fontFamily: BODY_FONT,
            fontSize: 24,
            fontWeight: 700,
            marginBottom: 14,
          }}
        >
          DỄ DÙNG TRÊN WINDOWS
        </div>
        <h2
          style={{
            margin: 0,
            fontFamily: DISPLAY_FONT,
            fontSize: 56,
            fontWeight: 700,
            lineHeight: 1.2,
            color: COLORS.ivory,
          }}
        >
          Chỉ <span style={{ color: COLORS.amber }}>3 bước</span> là xong
        </h2>
      </div>

      {/* Step Indicator Pills */}
      <div
        style={{
          position: "absolute",
          top: 340,
          left: 48,
          right: 48,
          display: "flex",
          justifyContent: "center",
          gap: 14,
        }}
      >
        {STEPS.map((st, idx) => {
          const isActive = idx === activeIdx;
          return (
            <div
              key={st.num}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 10,
                padding: "12px 20px",
                borderRadius: 999,
                backgroundColor: isActive
                  ? "rgba(242, 177, 102, 0.22)"
                  : "rgba(22, 32, 41, 0.72)",
                border: `2px solid ${isActive ? st.color : COLORS.border}`,
                boxShadow: isActive ? `0 0 22px ${COLORS.amberGlow}` : "none",
                transform: `scale(${isActive ? 1.05 : 0.96})`,
              }}
            >
              <span
                style={{
                  width: 34,
                  height: 34,
                  borderRadius: "50%",
                  backgroundColor: isActive ? st.color : COLORS.border,
                  color: isActive ? "#11181f" : COLORS.text,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontFamily: BODY_FONT,
                  fontSize: 20,
                  fontWeight: 800,
                }}
              >
                {st.num}
              </span>
              <span
                style={{
                  fontFamily: BODY_FONT,
                  fontSize: 22,
                  fontWeight: 700,
                  color: isActive ? COLORS.ivory : COLORS.muted,
                }}
              >
                {st.label}
              </span>
            </div>
          );
        })}
      </div>

      {/* 3D Perspective Floating App Window */}
      <div
        style={{
          position: "absolute",
          top: 445,
          left: 56,
          right: 56,
          display: "flex",
          justifyContent: "center",
          perspective: 1400,
        }}
      >
        <div
          style={{
            position: "relative",
            width: 960,
            borderRadius: 24,
            overflow: "hidden",
            border: `2.5px solid ${STEPS[activeIdx].color}`,
            boxShadow: `0 28px 65px rgba(0,0,0,0.72), 0 0 40px ${COLORS.amberGlow}`,
            transform: `rotateY(${tiltY}deg) scale(${scale})`,
            backgroundColor: COLORS.surface,
          }}
        >
          <Img
            src={staticFile(STEPS[activeIdx].img)}
            style={{
              width: "100%",
              height: "auto",
              display: "block",
            }}
          />

          {/* Step 3 Click Ripple + Pointer */}
          {activeIdx === 2 && clickPhase > 0 && (
            <div
              style={{
                position: "absolute",
                right: 170,
                bottom: 130,
                width: 90,
                height: 90,
                borderRadius: "50%",
                border: `4px solid ${COLORS.amber}`,
                transform: `scale(${rippleScale})`,
                opacity: rippleOpacity,
                pointerEvents: "none",
              }}
            />
          )}
        </div>
      </div>

      {/* Bouncing Voice Equalizer Chips (highlighted in Step 2, subtle otherwise) */}
      <div
        style={{
          position: "absolute",
          top: 1215,
          left: 56,
          right: 56,
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: 14,
        }}
      >
        {VOICE_CHIPS.map((name, i) => {
          const activeChip = activeIdx === 1 && i === 0;
          const barH = 10 + Math.abs(Math.sin(frame * 0.28 + i * 1.3)) * 16;
          return (
            <div
              key={name}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 10,
                padding: "10px 20px",
                borderRadius: 999,
                backgroundColor: activeChip
                  ? "rgba(110, 196, 167, 0.25)"
                  : "rgba(22, 32, 41, 0.85)",
                border: `1.5px solid ${activeChip ? COLORS.teal : COLORS.border}`,
                fontFamily: BODY_FONT,
                fontSize: 23,
                fontWeight: 600,
                color: activeChip ? COLORS.ivory : COLORS.text,
              }}
            >
              <span
                style={{
                  display: "inline-flex",
                  alignItems: "flex-end",
                  gap: 3,
                  height: 24,
                }}
              >
                <span
                  style={{
                    width: 4,
                    height: barH,
                    backgroundColor: activeChip ? COLORS.teal : COLORS.amber,
                    borderRadius: 2,
                  }}
                />
                <span
                  style={{
                    width: 4,
                    height: 26 - barH * 0.5,
                    backgroundColor: activeChip ? COLORS.teal : COLORS.amber,
                    borderRadius: 2,
                  }}
                />
              </span>
              <span>{name}</span>
            </div>
          );
        })}
      </div>

      <KineticCaptions captions={captions} />
    </AbsoluteFill>
  );
};
