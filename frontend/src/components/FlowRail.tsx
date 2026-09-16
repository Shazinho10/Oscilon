import { NODES } from '../lib/flow';
import type { FlowValues, Stage } from '../types';

interface FlowRailProps {
  stage: Stage;
  values: FlowValues;
  stageLabel: string;
}

export default function FlowRail({ stage, values, stageLabel }: FlowRailProps) {
  // The rail stores NOTHING. It works out what to draw from `stage`.
  // Anything you can calculate, calculate — don't store it twice.
  const currentIndex = NODES.findIndex((n) => n.id === stage);

  return (
    <aside className="rail">
      <div className="rail-inner">
        <h2>
          Flow <span className="now">{stageLabel}</span>
        </h2>

        <div className="flow">
          {NODES.map((node, i) => {
            const status = i < currentIndex ? 'done' : i === currentIndex ? 'on' : '';
            const value = values[node.id];

            return (
              <div key={node.id} className={`node ${node.kind} ${status}`}>
                {node.label}
                {value && <span className="val">{value}</span>}
                <span className="k">{node.hint}</span>
              </div>
            );
          })}
        </div>

        <div className="railnote">
          Video is <b>Oscilon</b> working alone — directing, coding, reviewing, and rendering with
          no pauses. Restart from the top bar any time.
        </div>
      </div>
    </aside>
  );
}
