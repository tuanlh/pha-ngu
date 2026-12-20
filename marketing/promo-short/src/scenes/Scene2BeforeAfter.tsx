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

export const Scene2BeforeAfter: React.FC<{
  captions: CaptionItem[];
  durationFrames: number;
}> = ({ captions, durationFrames }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Transition point around 42% of the scene (when voice switches to "Với Phá Ngữ...")
  const switchFrame = Math.round(durationFrames * 0.41);
  const isAfter = frame >= switchFrame;

  const zoom = interpolate(frame, [0, durationFrames], [1.0, 1.09], {
    extrapolateRight: "clamp",
  });

  // Before card shake
  const beforeShake = !isAfter ? Math.sin(frame * 1.1) * 4 : 0;
  const beforePop = spring({
    frame,
    fps,
    config: { damping: 14, stiffness: 180 },
  });

  // Wipe beam & After card reveal
  const wipeProgress = interpolate(
    frame,
    [switchFrame - 8, switchFrame + 12],
    [0, 1],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );
  const afterPop = spring({
    frame: Math.max(0, frame - switchFrame),
    fps,
    config: { damping: 13, stiffness: 170 },
  });

  const beforeOpacity = interpolate(
    frame,
    [switchFrame - 6, switchFrame + 6],
    [1, 0.25],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );
  const beforeScale = interpolate(
    frame,
    [switchFrame - 6, switchFrame + 8],
    [1, 0.92],
    { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
  );

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      <Img
        src={staticFile("illustrations/scene2-xianxia-clash.png")}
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
            "linear-gradient(180deg, rgba(10,16,22,0.88) 0%, rgba(10,16,22,0.45) 45%, rgba(10,16,22,0.92) 100%)",
        }}
      />

      <AmbientBackdrop tint={isAfter ? "teal" : "danger"} />

      {/* Header */}
      <div
        style={{
          position: "absolute",
          top: 140,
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
            backgroundColor: isAfter
              ? "rgba(110, 196, 167, 0.2)"
              : "rgba(255, 92, 92, 0.2)",
            border: `1.5px solid ${isAfter ? COLORS.teal : COLORS.danger}`,
            color: isAfter ? COLORS.teal : "#ffb4b4",
            fontFamily: BODY_FONT,
            fontSize: 24,
            fontWeight: 700,
            letterSpacing: 1,
            marginBottom: 14,
          }}
        >
          {isAfter ? "SAU KHI DÙNG PHÁ NGỮ" : "THUYẾT MINH AI THƯỜNG"}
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
          {isAfter ? (
            <>
              Chuẩn <span style={{ color: COLORS.teal }}>vai vế & tên gọi</span>
            </>
          ) : (
            <>
              Nhầm người,{" "}
              <span style={{ color: COLORS.danger }}>loạn xưng hô!</span>
            </>
          )}
        </h2>
      </div>

      {/* Cards container */}
      <div
        style={{
          position: "absolute",
          top: 390,
          left: 64,
          right: 64,
          display: "flex",
          flexDirection: "column",
          gap: 28,
        }}
      >
        {/* BEFORE Card */}
        <div
          style={{
            opacity: beforePop * beforeOpacity,
            transform: `translateX(${beforeShake}px) scale(${beforeScale})`,
            backgroundColor: "rgba(32, 14, 18, 0.86)",
            border: `2px solid ${COLORS.danger}`,
            boxShadow: `0 16px 40px rgba(0,0,0,0.55), 0 0 28px ${COLORS.dangerGlow}`,
            borderRadius: 28,
            padding: "28px 32px",
            backdropFilter: "blur(12px)",
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 14,
              marginBottom: 16,
              fontFamily: BODY_FONT,
              fontSize: 26,
              fontWeight: 800,
              color: COLORS.danger,
            }}
          >
            <span>❌ TRƯỚC</span>
            <span style={{ color: COLORS.muted, fontWeight: 500 }}>
              · AI dịch rời rạc
            </span>
          </div>
          <div
            style={{
              fontFamily: BODY_FONT,
              fontSize: 32,
              fontWeight: 700,
              color: "#ffe3e3",
              lineHeight: 1.4,
              marginBottom: 10,
            }}
          >
            “Đệ tử gọi sư phụ là <span style={{ color: COLORS.danger }}>NGƯƠI</span>?!”
          </div>
          <div
            style={{
              fontFamily: BODY_FONT,
              fontSize: 26,
              color: "#d4b2b2",
            }}
          >
            Tên nhân vật & tông môn nhảy loạn xạ qua từng tập
          </div>
        </div>

        {/* AFTER Card */}
        {frame >= switchFrame - 4 && (
          <div
            style={{
              opacity: afterPop,
              transform: `translateY(${interpolate(afterPop, [0, 1], [40, 0])}px) scale(${interpolate(afterPop, [0, 1], [0.9, 1])})`,
              backgroundColor: "rgba(14, 34, 34, 0.9)",
              border: `2.5px solid ${COLORS.teal}`,
              boxShadow: `0 20px 48px rgba(0,0,0,0.6), 0 0 36px ${COLORS.tealGlow}`,
              borderRadius: 28,
              padding: "30px 32px",
              backdropFilter: "blur(12px)",
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                marginBottom: 16,
              }}
            >
              <span
                style={{
                  fontFamily: BODY_FONT,
                  fontSize: 28,
                  fontWeight: 800,
                  color: COLORS.teal,
                }}
              >
                ✅ PHÁ NGỮ
              </span>
              <span
                style={{
                  padding: "6px 16px",
                  borderRadius: 999,
                  backgroundColor: "rgba(242, 177, 102, 0.18)",
                  border: `1px solid ${COLORS.amber}`,
                  color: COLORS.amber,
                  fontFamily: BODY_FONT,
                  fontSize: 22,
                  fontWeight: 700,
                }}
              >
                Nhìn khung hình nhận đúng người
              </span>
            </div>

            <div
              style={{
                fontFamily: BODY_FONT,
                fontSize: 34,
                fontWeight: 700,
                color: COLORS.ivory,
                lineHeight: 1.4,
                marginBottom: 12,
              }}
            >
              Sư phụ ⇄ Đệ tử{" "}
              <span style={{ color: COLORS.teal }}>xưng hô chuẩn xác</span>
            </div>
            <div
              style={{
                fontFamily: BODY_FONT,
                fontSize: 26,
                color: "#c2e4d8",
                lineHeight: 1.4,
              }}
            >
              Nhất quán 1 tên gọi Hán Việt suốt cả bộ phim
            </div>
          </div>
        )}
      </div>

      {/* Golden transition beam wipe */}
      {wipeProgress > 0 && wipeProgress < 1 && (
        <div
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: `${wipeProgress * 115 - 10}%`,
            width: 18,
            background: `linear-gradient(180deg, transparent, ${COLORS.amber}, ${COLORS.ivory}, ${COLORS.teal}, transparent)`,
            boxShadow: `0 0 60px 24px ${COLORS.amberGlow}`,
            transform: "skewX(-12deg)",
          }}
        />
      )}

      <KineticCaptions captions={captions} />
    </AbsoluteFill>
  );
};
