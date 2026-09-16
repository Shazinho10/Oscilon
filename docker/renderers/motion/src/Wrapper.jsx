import React from 'react';
import {
  AbsoluteFill,
  OffthreadVideo,
  Sequence,
  interpolate,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';

const FPS = 30;
const CORAL = '#FF7759';
const CREAM = '#F4EFE7';
const INK = '#0B0B0C';

function TitleCard({title, hook}) {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [0, 12, 90], [0, 1, 1], {
    extrapolateRight: 'clamp',
  });
  const y = interpolate(frame, [0, 16], [18, 0], {extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill
      style={{
        backgroundColor: INK,
        color: CREAM,
        fontFamily: 'Georgia, "Times New Roman", serif',
        justifyContent: 'center',
        padding: 120,
        opacity,
        transform: `translateY(${y}px)`,
      }}
    >
      <div style={{fontSize: 22, letterSpacing: '0.22em', color: CORAL, textTransform: 'uppercase'}}>
        Oscilon
      </div>
      <div style={{fontSize: 72, lineHeight: 1.1, marginTop: 24, fontWeight: 600}}>{title}</div>
      {hook ? (
        <div style={{fontSize: 28, marginTop: 28, opacity: 0.78, maxWidth: 1100}}>{hook}</div>
      ) : null}
    </AbsoluteFill>
  );
}

function EndCard({title, takeaway}) {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [0, 10], [0, 1], {extrapolateRight: 'clamp'});
  return (
    <AbsoluteFill
      style={{
        backgroundColor: INK,
        color: CREAM,
        fontFamily: 'Georgia, "Times New Roman", serif',
        justifyContent: 'center',
        padding: 120,
        opacity,
      }}
    >
      <div style={{fontSize: 22, letterSpacing: '0.22em', color: CORAL, textTransform: 'uppercase'}}>
        Takeaway
      </div>
      <div style={{fontSize: 52, lineHeight: 1.2, marginTop: 24, fontWeight: 600}}>
        {takeaway || title}
      </div>
    </AbsoluteFill>
  );
}

function LowerThird({text}) {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const opacity = interpolate(
    frame,
    [0, 8, Math.max(9, durationInFrames - 8), durationInFrames],
    [0, 1, 1, 0],
    {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'},
  );
  return (
    <AbsoluteFill style={{justifyContent: 'flex-end', padding: 72, opacity}}>
      <div
        style={{
          alignSelf: 'flex-start',
          background: 'rgba(11,11,12,0.78)',
          color: CREAM,
          borderLeft: `4px solid ${CORAL}`,
          padding: '16px 22px',
          fontSize: 28,
          fontFamily: 'Georgia, "Times New Roman", serif',
        }}
      >
        {text}
      </div>
    </AbsoluteFill>
  );
}

function Caption({text}) {
  return (
    <AbsoluteFill style={{justifyContent: 'flex-end', alignItems: 'center', paddingBottom: 48}}>
      <div
        style={{
          maxWidth: 1400,
          background: 'rgba(11,11,12,0.7)',
          color: CREAM,
          padding: '12px 20px',
          fontSize: 24,
          textAlign: 'center',
          fontFamily: 'system-ui, sans-serif',
        }}
      >
        {text}
      </div>
    </AbsoluteFill>
  );
}

export const Wrapper = ({
  title,
  hook,
  takeaway,
  sciencePath,
  scienceDurationSeconds,
  titleDurationSeconds,
  endCardDurationSeconds,
  lowerThirds,
  captions,
}) => {
  const titleFrames = Math.max(1, Math.round((titleDurationSeconds || 4) * FPS));
  const scienceFrames = Math.max(1, Math.round((scienceDurationSeconds || 8) * FPS));
  const endFrames = Math.max(1, Math.round((endCardDurationSeconds || 5) * FPS));

  return (
    <AbsoluteFill style={{backgroundColor: INK}}>
      <Sequence durationInFrames={titleFrames}>
        <TitleCard title={title} hook={hook} />
      </Sequence>
      <Sequence from={titleFrames} durationInFrames={scienceFrames}>
        <AbsoluteFill>
          <OffthreadVideo
            src={sciencePath}
            style={{width: '100%', height: '100%', objectFit: 'contain', background: INK}}
            pauseWhenBuffering
          />
          {(lowerThirds || []).map((item, index) => {
            const from = Math.round((item.startSeconds || 0) * FPS);
            const duration = Math.max(8, Math.round((item.durationSeconds || 3) * FPS));
            return (
              <Sequence key={`${item.text}-${index}`} from={from} durationInFrames={duration}>
                <LowerThird text={item.text} />
              </Sequence>
            );
          })}
          {(captions || []).map((item, index) => {
            const from = Math.round((item.startSeconds || 0) * FPS);
            const end = Math.round((item.endSeconds || scienceDurationSeconds) * FPS);
            return (
              <Sequence key={`cap-${index}`} from={from} durationInFrames={Math.max(8, end - from)}>
                <Caption text={item.text} />
              </Sequence>
            );
          })}
        </AbsoluteFill>
      </Sequence>
      <Sequence from={titleFrames + scienceFrames} durationInFrames={endFrames}>
        <EndCard title={title} takeaway={takeaway} />
      </Sequence>
    </AbsoluteFill>
  );
};
