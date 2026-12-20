import React from "react";
import {
  AbsoluteFill,
  Audio,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
} from "remotion";
import timeline from "./timeline.json";
import { Scene1Hook } from "./scenes/Scene1Hook";
import { Scene2BeforeAfter } from "./scenes/Scene2BeforeAfter";
import { Scene3AudioLayers } from "./scenes/Scene3AudioLayers";
import { Scene4ThreeSteps } from "./scenes/Scene4ThreeSteps";
import { Scene5ProofMeta } from "./scenes/Scene5ProofMeta";
import { Scene6CTA } from "./scenes/Scene6CTA";
import { COLORS } from "./theme";

const FADE_FRAMES = 8;

const SceneWrapper: React.FC<{
  durationFrames: number;
  isFirst?: boolean;
  isLast?: boolean;
  children: React.ReactNode;
}> = ({ durationFrames, isFirst, isLast, children }) => {
  const frame = useCurrentFrame();
  const fadeIn = isFirst
    ? 1
    : interpolate(frame, [0, FADE_FRAMES], [0, 1], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });
  const fadeOut = isLast
    ? 1
    : interpolate(frame, [durationFrames - FADE_FRAMES, durationFrames], [1, 0], {
        extrapolateLeft: "clamp",
        extrapolateRight: "clamp",
      });

  return <AbsoluteFill style={{ opacity: Math.min(fadeIn, fadeOut) }}>{children}</AbsoluteFill>;
};

export const PromoVideo: React.FC = () => {
  const scenes = timeline.scenes;
  const s6 = scenes[5];
  const ctaHoldStart = s6.startFrame + s6.audioFrames;

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg }}>
      {/* Background music bed: ducked under voice, gently rises on final CTA hold */}
      <Audio
        src={staticFile("audio/bgm.wav")}
        volume={(f) =>
          interpolate(
            f,
            [0, 15, ctaHoldStart, ctaHoldStart + 18],
            [0.08, 0.14, 0.14, 0.24],
            { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
          )
        }
      />

      {scenes.map((sc, idx) => (
        <Sequence
          key={sc.id}
          from={sc.startFrame}
          durationInFrames={sc.durationFrames}
        >
          <Audio src={staticFile(sc.audioFile)} volume={1.0} />

          {/* Transition SFX */}
          {idx > 0 && idx < 5 && (
            <Audio src={staticFile("audio/sfx-whoosh.wav")} volume={0.35} />
          )}
          {idx === 5 && (
            <Audio src={staticFile("audio/sfx-chime.wav")} volume={0.42} />
          )}

          <SceneWrapper
            durationFrames={sc.durationFrames}
            isFirst={idx === 0}
            isLast={idx === scenes.length - 1}
          >
            {sc.id === "s1" && (
              <Scene1Hook
                captions={sc.captions}
                durationFrames={sc.durationFrames}
              />
            )}
            {sc.id === "s2" && (
              <Scene2BeforeAfter
                captions={sc.captions}
                durationFrames={sc.durationFrames}
              />
            )}
            {sc.id === "s3" && <Scene3AudioLayers captions={sc.captions} />}
            {sc.id === "s4" && (
              <Scene4ThreeSteps
                captions={sc.captions}
                durationFrames={sc.durationFrames}
              />
            )}
            {sc.id === "s5" && (
              <Scene5ProofMeta
                captions={sc.captions}
                durationFrames={sc.durationFrames}
              />
            )}
            {sc.id === "s6" && <Scene6CTA captions={sc.captions} />}
          </SceneWrapper>
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
