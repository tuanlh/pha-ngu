import React from "react";
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { AmbientBackdrop } from "../components/AmbientBackdrop";
import { CaptionItem, KineticCaptions } from "../components/KineticCaptions";
import { BODY_FONT, COLORS, DISPLAY_FONT } from "../theme";

interface WaveTrackProps {
  title: string;
  subtitle: string;
  icon: string;
  color: string;
  glow: string;
  freq: number;
  amp: number;
  phaseOffset: number;
  delay: number;
}

const WaveTrack: React.FC<WaveTrackProps> = ({
  title,
  subtitle,
  icon,
  color,
  glow,
  freq,
  amp,
  phaseOffset,
  delay,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const pop = spring({
    frame: Math.max(0, frame - delay),
    fps,
    config: { damping: 14, stiffness: 170 },
  });

  const width = 840;
  const height = 82;
  const midY = height / 2;

  const points: string[] = [];
  for (let x = 0; x <= width; x += 12) {
    const norm = x / width;
    const envelope = Math.sin(norm * Math.PI);
    const y =
      midY +
      Math.sin(x * freq + frame * 0.24 + phaseOffset) * amp * envelope +
      Math.cos(x * freq * 1.9 - frame * 0.16) * (amp * 0.38) * envelope;
    points.push(`${x},${y.toFixed(1)}`);
  }

  return (
    <div
      style={{
        opacity: pop,
        transform: `translateY(${interpolate(pop, [0, 1], [32, 0])}px) scale(${interpolate(pop, [0, 1], [0.94, 1])})`,
        backgroundColor: COLORS.surfaceGlass,
        border: `2px solid ${color}`,
        boxShadow: `0 14px 36px rgba(0,0,0,0.45), 0 0 24px ${glow}`,
        borderRadius: 26,
        padding: "22px 28px",
        backdropFilter: "blur(12px)",
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: 10,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <span style={{ fontSize: 34 }}>{icon}</span>
          <div>
            <div
              style={{
                fontFamily: BODY_FONT,
                fontSize: 30,
                fontWeight: 700,
                color: COLORS.ivory,
              }}
            >
              {title}
            </div>
            <div
              style={{
                fontFamily: BODY_FONT,
                fontSize: 22,
                color: COLORS.text,
              }}
            >
              {subtitle}
            </div>
          </div>
        </div>
        <span
          style={{
            padding: "4px 14px",
            borderRadius: 999,
            backgroundColor: "rgba(255,255,255,0.08)",
            color,
            fontFamily: BODY_FONT,
            fontSize: 20,
            fontWeight: 700,
          }}
        >
          GIỮ TRỌN
        </span>
      </div>

      <svg width="100%" height={height} viewBox={`0 0 ${width} ${height}`}>
        <polyline
          fill="none"
          stroke={color}
          strokeWidth={5}
          strokeLinecap="round"
          strokeLinejoin="round"
          points={points.join(" ")}
          style={{ filter: `drop-shadow(0 0 8px ${color})` }}
        />
      </svg>
    </div>
  );
};

export const Scene3AudioLayers: React.FC<{
  captions: CaptionItem[];
}> = ({ captions }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const headerPop = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 180 },
  });

  const badgePop = spring({
    frame: Math.max(0, frame - 68),
    fps,
    config: { damping: 12, stiffness: 190 },
  });
  const badgePulse = 1 + 0.03 * Math.sin(frame * 0.16);

  return (
    <AbsoluteFill
      style={{
        background: `linear-gradient(170deg, #0b1218 0%, #13222e 52%, #0c141c 100%)`,
        overflow: "hidden",
      }}
    >
      <AmbientBackdrop tint="amber" />

      {/* Title */}
      <div
        style={{
          position: "absolute",
          top: 145,
          left: 56,
          right: 56,
          textAlign: "center",
          opacity: headerPop,
          transform: `translateY(${interpolate(headerPop, [0, 1], [-30, 0])}px)`,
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
          ÂM THANH 3 LỚP SỐNG ĐỘNG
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
          Giữ trọn <span style={{ color: COLORS.amber }}>cảm xúc gốc</span>
        </h2>
      </div>

      {/* 3 Animated Audio Tracks */}
      <div
        style={{
          position: "absolute",
          top: 390,
          left: 60,
          right: 60,
          display: "flex",
          flexDirection: "column",
          gap: 24,
        }}
      >
        <WaveTrack
          icon="🎵"
          title="Nhạc nền phim gốc"
          subtitle="Êm ái, không bị giật cục phập phồng"
          color={COLORS.amber}
          glow={COLORS.amberGlow}
          freq={0.025}
          amp={22}
          phaseOffset={0}
          delay={6}
        />
        <WaveTrack
          icon="🎭"
          title="Tiếng cười, khóc diễn viên"
          subtitle="Giữ nguyên sắc thái, không xóa sạch"
          color={COLORS.teal}
          glow={COLORS.tealGlow}
          freq={0.036}
          amp={24}
          phaseOffset={2.1}
          delay={22}
        />
        <WaveTrack
          icon="🎙️"
          title="Giọng thuyết minh Việt"
          subtitle="Ấm áp, rõ nét, khớp nhịp từng câu"
          color={COLORS.ivory}
          glow="rgba(244, 230, 200, 0.25)"
          freq={0.048}
          amp={20}
          phaseOffset={4.2}
          delay={38}
        />
      </div>

      {/* Convergence Cinema Badge */}
      <div
        style={{
          position: "absolute",
          top: 1210,
          left: 80,
          right: 80,
          display: "flex",
          justifyContent: "center",
          opacity: badgePop,
          transform: `scale(${interpolate(badgePop, [0, 1], [0.85, 1]) * badgePulse})`,
        }}
      >
        <div
          style={{
            padding: "18px 34px",
            borderRadius: 999,
            background: `linear-gradient(90deg, rgba(242,177,102,0.22), rgba(110,196,167,0.22))`,
            border: `2px solid ${COLORS.amber}`,
            boxShadow: `0 0 36px ${COLORS.amberGlow}`,
            fontFamily: BODY_FONT,
            fontSize: 30,
            fontWeight: 700,
            color: COLORS.ivory,
            textAlign: "center",
          }}
        >
          🎬 Đã tai như xem ngoài rạp!
        </div>
      </div>

      <KineticCaptions captions={captions} />
    </AbsoluteFill>
  );
};
