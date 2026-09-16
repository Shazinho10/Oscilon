interface ProgressCardProps {
  title: string;
  steps: string[];
  active: number; // -1 = waiting, steps.length = all done
}

export default function ProgressCard({ title, steps, active }: ProgressCardProps) {
  const finished = Math.max(0, Math.min(active, steps.length));
  const percent = Math.round((finished / steps.length) * 100);

  return (
    <div className="card out">
      <div className="card-head">
        <div className="t">
          <span className="tag o">Oscilon</span>
          <h3>{title}</h3>
        </div>
        <span className="meta">{percent}%</span>
      </div>

      <div className="steps">
        {steps.map((label, i) => {
          const state = i < active ? 'done' : i === active ? 'on' : '';
          return (
            <div key={label} className={`step ${state}`}>
              <span className="dot" />
              {label}
            </div>
          );
        })}
      </div>

      <div className="bar">
        <i style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}
