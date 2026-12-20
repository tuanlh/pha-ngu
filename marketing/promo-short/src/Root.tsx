import React from "react";
import { Composition } from "remotion";
import { PromoVideo } from "./PromoVideo";
import timeline from "./timeline.json";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="PromoShort"
      component={PromoVideo}
      durationInFrames={timeline.totalFrames}
      fps={timeline.fps}
      width={1080}
      height={1920}
    />
  );
};
