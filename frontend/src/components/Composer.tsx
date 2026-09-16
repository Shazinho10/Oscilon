import { useEffect, useRef, useState } from 'react';

const SUGGESTIONS = [
  "Newton's 3rd law",
  'Why the sky is blue',
  'How vaccines train the immune system',
];

interface ComposerProps {
  onSend: (text: string) => void;
  showSuggestions: boolean;
  voiceover: boolean;
  onToggleVoice: () => void;
  busy: boolean;
}

export default function Composer({
  onSend,
  showSuggestions,
  voiceover,
  onToggleVoice,
  busy,
}: ComposerProps) {
  // A CONTROLLED INPUT: the textarea's value comes from state, and typing
  // updates that state. React is the single source of truth, not the DOM.
  const [text, setText] = useState('');
  const areaRef = useRef<HTMLTextAreaElement>(null);

  // Grow the box as you type. This needs the real DOM element, which is
  // what useRef gives us.
  useEffect(() => {
    const el = areaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = Math.min(el.scrollHeight, 150) + 'px';
  }, [text]);

  function submit() {
    const value = text.trim();
    if (!value || busy) return;
    onSend(value);
    setText('');
  }

  return (
    <div className="composer-wrap">
      <div className="composer">
        <textarea
          ref={areaRef}
          rows={1}
          value={text}
          placeholder="e.g. Newton's 3rd law — or add who it's for, what to show, what to skip"
          aria-label="Describe the concept to explain"
          disabled={busy}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <button
          type="button"
          className={`voice-toggle${voiceover ? ' on' : ''}`}
          disabled={busy}
          aria-pressed={voiceover}
          aria-label={voiceover ? 'Voice over on' : 'Voice over off'}
          onClick={onToggleVoice}
        >
          Voice over
        </button>
        <button className="send" disabled={busy || !text.trim()} onClick={submit} aria-label="Send">
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <path
              d="M8 13V3M8 3L4 7M8 3l4 4"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
      </div>

      {showSuggestions ? (
        <div className="suggest">
          {SUGGESTIONS.map((s) => (
            <button key={s} onClick={() => setText(s)}>
              {s}
            </button>
          ))}
        </div>
      ) : (
        <div className="hint">Runs the real Oscilon pipeline — rendering can take a few minutes.</div>
      )}
    </div>
  );
}
