import { formatTime } from '../lib/helpers';
import type { VideoResult } from '../types';

interface VideoCardProps {
  video: VideoResult;
  voiceover: boolean;
  resolved: boolean;
  onRunAgain: () => void;
  onRestart: () => void;
}

export default function VideoCard({
  video,
  voiceover,
  resolved,
  onRunAgain,
  onRestart,
}: VideoCardProps) {
  return (
    <div className="card out">
      <div className="card-head">
        <div className="t">
          <span className="tag o">Oscilon</span>
          <h3>{video.sceneName}</h3>
        </div>
        <span className="meta">
          MP4 · {formatTime(video.durationSeconds)} · {voiceover ? 'voiced' : 'silent'}
        </span>
      </div>

      <div className="real-video">
        {/* This is a real <video> tag pointed at the file the CLI just rendered —
            nothing here is simulated. */}
        <video controls preload="metadata" src={video.videoUrl} />
      </div>

      {!resolved && (
        <div className="card-foot">
          <button className="choice" onClick={onRunAgain}>
            Run again
          </button>
          <a className="choice sub" href={video.videoUrl} download>
            Download
          </a>
          <span className="spacer" />
          <button className="ghost" onClick={onRestart}>
            Restart
          </button>
        </div>
      )}
    </div>
  );
}
