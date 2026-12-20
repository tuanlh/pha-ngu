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

const STAT_CARDS = [
  { icon: "🎙️", title: "25 Giọng Việt", sub: "14 nam · 11 nữ tự nhiên", delay: 24 },
  { icon: "💎", title: "Miễn phí 100%", sub: "Mã nguồn mở cho Windows", delay: 42 },
  { icon: "⚡", title: "Chạy ngay trên máy", sub: "Tập dài mấy tiếng vẫn mượt", delay: 60 },
];

export const Scene5ProofMeta: React.FC<{
  captions: CaptionItem[];
  durationFrames: number;
}> = ({ captions, durationFrames }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const zoom = interpolate(frame, [0, durationFrames], [1.0, 1.1], {
    extrapolateRight: "clamp",
  });

  const pillSpring = spring({
    frame,
    fps,
    config: { damping: 12, stiffness: 180 },
  });
  const pulse = 1 + 0.03 * Math.sin(frame * 0.22);

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      <Img
        src={staticFile("illustrations/scene6-happy-viewer.png")}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          transform: `scale(${zoom})`,
        }}
      />

      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "linear-gradient(180deg, rgba(10,16,22,0.88) 0%, rgba(10,16,22,0.42) 48%, rgba(10,16,22,0.92) 100%)",
        }}
      />

      <AmbientBackdrop tint="teal" />

      {/* Meta Voice Proof Pill */}
      <div
        style={{
          position: "absolute",
          top: 150,
          left: 56,
          right: 56,
          textAlign: "center",
          opacity: pillSpring,
          transform: `scale(${interpolate(pillSpring, [0, 1], [0.85, 1]) * pulse})`,
        }}
      >
        <div
          style={{
            display: "inline-block",
            padding: "14px 28px",
            borderRadius: 999,
            backgroundColor: "rgba(110, 196, 167, 0.22)",
            border: `2px solid ${COLORS.teal}`,
            boxShadow: `0 0 32px ${COLORS.tealGlow}`,
            fontFamily: BODY_FONT,
            fontSize: 28,
            fontWeight: 700,
            color: COLORS.ivory,
            marginBottom: 20,
          }}
        >
          🎙️ Giọng bạn đang nghe là của Phá Ngữ!
        </div>
        <h2
          style={{
            margin: 0,
            fontFamily: DISPLAY_FONT,
            fontSize: 56,
            fontWeight: 700,
            lineHeight: 1.2,
            color: COLORS.ivory,
            textShadow: "0 6px 24px rgba(0,0,0,0.8)",
          }}
        >
          Nhanh, gọn,{" "}
          <span style={{ color: COLORS.amber }}>chất lượng thật</span>
        </h2>
      </div>

      {/* 3 Staggered Value Cards */}
      <div
        style={{
          position: "absolute",
          top: 430,
          left: 64,
          right: 64,
          display: "flex",
          flexDirection: "column",
          gap: 22,
        }}
      >
        {STAT_CARDS.map((card) => {
          const pop = spring({
            frame: Math.max(0, frame - card.delay),
            fps,
            config: { damping: 13, stiffness: 185 },
          });
          return (
            <div
              key={card.title}
              style={{
                opacity: pop,
                transform: `translateX(${interpolate(pop, [0, 1], [-48, 0])}px)`,
                display: "flex",
                alignItems: "center",
                gap: 22,
                backgroundColor: COLORS.surfaceGlass,
                border: `2px solid ${COLORS.border}`,
                boxShadow: "0 14px 36px rgba(0,0,0,0.5)",
                borderRadius: 24,
                padding: "22px 28px",
                backdropFilter: "blur(12px)",
              }}
            >
              <div
                style={{
                  width: 72,
                  height: 72,
                  borderRadius: 20,
                  backgroundColor: "rgba(242, 177, 102, 0.16)",
                  border: `1.5px solid ${COLORS.amber}`,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontSize: 38,
                  flexShrink: 0,
                }}
              >
                {card.icon}
              </div>
              <div>
                <div
                  style={{
                    fontFamily: BODY_FONT,
                    fontSize: 32,
                    fontWeight: 800,
                    color: COLORS.ivory,
                  }}
                >
                  {card.title}
                </div>
                <div
                  style={{
                    fontFamily: BODY_FONT,
                    fontSize: 25,
                    color: COLORS.text,
                  }}
                >
                  {card.sub}
                </div>
              </div>
            </div>
          );
        })}
      </div>

      <KineticCaptions captions={captions} />
    </AbsoluteFill>
  );
};
