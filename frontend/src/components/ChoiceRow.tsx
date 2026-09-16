import type { ChoiceAction, ChoiceOption } from '../types';

interface ChoiceRowProps {
  options: ChoiceOption[];
  resolved: boolean;
  onChoose: (action: ChoiceAction) => void;
}

/* This component has no idea what "Yes" means. It draws buttons and
   shouts the action back up to App, which decides what happens.
   Passing a function down as a prop is how a child talks to its parent. */

export default function ChoiceRow({ options, resolved, onChoose }: ChoiceRowProps) {
  return (
    <div className={`choices${resolved ? ' spent' : ''}`}>
      {options.map((opt) => (
        <button
          key={opt.action + opt.label}
          className={`choice${opt.sub ? ' sub' : ''}`}
          onClick={() => onChoose(opt.action)}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}
