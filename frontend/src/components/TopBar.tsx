interface TopBarProps {
  title: string;
  stageLabel: string;
  onRestart: () => void;
}

export default function TopBar({ title, stageLabel, onRestart }: TopBarProps) {
  return (
    <div className="topbar">
      <div className="crumb">
        <b>{title}</b>
        <span className="pill">{stageLabel}</span>
      </div>
      <div className="topacts">
        <button className="ghost bordered" onClick={onRestart}>
          Restart
        </button>
      </div>
    </div>
  );
}
