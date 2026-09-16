import type { BridgeStatus } from './api';

const STEPS = ['Directing', 'Animating', 'Building video'];

/** Plain-language stages shown while the backend pipeline runs. */
export function stepsFor(): string[] {
  return [...STEPS];
}

/** Where the pipeline's real JobStatus lands in that step list.
 *  The real graph can loop backwards (a failed review sends it back to
 *  "generating"), so this is recomputed fresh on every poll rather than
 *  only moving forward. */
export function activeIndexFor(status: BridgeStatus): number {
  switch (status) {
    case 'starting':
    case 'queued':
    case 'generating':
      return 0;
    case 'reviewing_code':
      return 1;
    case 'rendering_preview':
    case 'reviewing_visuals':
    case 'rendering_final':
      return 2;
    case 'completed':
      return STEPS.length;
    default:
      return -1;
  }
}
