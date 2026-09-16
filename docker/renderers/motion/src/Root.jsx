import React from 'react';
import {Composition} from 'remotion';
import {Wrapper} from './Wrapper.jsx';

const FPS = 30;

export const RemotionRoot = () => {
  return (
    <Composition
      id="Wrapper"
      component={Wrapper}
      fps={FPS}
      width={1920}
      height={1080}
      durationInFrames={300}
      defaultProps={{
        title: 'Oscilon',
        hook: '',
        takeaway: '',
        sciencePath: '/input/science.mp4',
        scienceDurationSeconds: 8,
        titleDurationSeconds: 4,
        endCardDurationSeconds: 5,
        lowerThirds: [],
        captions: [],
      }}
      calculateMetadata={({props}) => {
        const title = Number(props.titleDurationSeconds) || 4;
        const science = Number(props.scienceDurationSeconds) || 8;
        const end = Number(props.endCardDurationSeconds) || 5;
        return {
          durationInFrames: Math.max(1, Math.round((title + science + end) * FPS)),
        };
      }}
    />
  );
};
