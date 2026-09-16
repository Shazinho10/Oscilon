import { useEffect, useRef, useState } from 'react';
import Hero from './Hero';
import Logo from './Logo';
import ChoiceRow from './ChoiceRow';
import ProgressCard from './ProgressCard';
import VideoCard from './VideoCard';
import { prefersReducedMotion } from '../lib/helpers';
import type { ChoiceAction, Message } from '../types';

interface ThreadProps {
  messages: Message[];
  started: boolean;
  onChoose: (messageId: string, action: ChoiceAction) => void;
  onRunAgain: (messageId: string) => void;
  onRestart: () => void;
}

/* ---------- the typewriter effect ---------- */

function useTypewriter(text: string, speed = 13) {
  const [shown, setShown] = useState(prefersReducedMotion ? text : '');

  useEffect(() => {
    if (prefersReducedMotion) {
      setShown(text);
      return;
    }
    setShown('');
    let i = 0;
    const id = setInterval(() => {
      i += 1;
      setShown(text.slice(0, i));
      if (i >= text.length) clearInterval(id);
    }, speed);
    return () => clearInterval(id); // cleanup again — same rule as VideoCard
  }, [text, speed]);

  return shown;
}

function AssistantText({ text }: { text: string }) {
  const shown = useTypewriter(text);
  const typing = shown.length < text.length;
  return <p className={typing ? 'caret' : undefined}>{shown}</p>;
}

/* ---------- the list ---------- */

export default function Thread(props: ThreadProps) {
  const { messages, started } = props;
  const bottomRef = useRef<HTMLDivElement>(null);

  // Scroll to the bottom whenever a message is added or changed.
  // useRef is how you get a handle on a real DOM element in React.
  useEffect(() => {
    bottomRef.current?.scrollIntoView({
      behavior: prefersReducedMotion ? 'auto' : 'smooth',
      block: 'end',
    });
  }, [messages]);

  return (
    <div className={`thread${started ? '' : ' is-empty'}`}>
      <div className="col">
        {!started && <Hero />}

        {messages.map((msg) => (
          <MessageItem key={msg.id} msg={msg} {...props} />
        ))}

        <div ref={bottomRef} />
      </div>
    </div>
  );
}

/* ---------- one message ---------- */

function MessageItem({ msg, ...h }: ThreadProps & { msg: Message }) {
  // Because every Message has a different `kind`, TypeScript knows exactly
  // which fields exist inside each branch below. Try typing `msg.` in a
  // branch and watch the autocomplete change.
  switch (msg.kind) {
    case 'user':
      return (
        <div className="msg user">
          <div className="bubble">
            {msg.tick && <span className="tick">{msg.tick}</span>}
            {msg.text}
          </div>
        </div>
      );

    case 'assistant':
      return (
        <div className="msg ai">
          <Logo className="avatar" flat="#FF9C7E" />
          <div className="ai-body">
            <AssistantText text={msg.text} />
          </div>
        </div>
      );

    case 'choices':
      return (
        <div className="msg ai">
          <div style={{ width: 27, flex: 'none' }} />
          <div className="ai-body">
            <ChoiceRow
              options={msg.options}
              resolved={msg.resolved}
              onChoose={(action) => h.onChoose(msg.id, action)}
            />
          </div>
        </div>
      );

    case 'progress':
      return (
        <div className="msg ai">
          <Logo className="avatar" flat="#FF9C7E" />
          <div className="ai-body">
            <ProgressCard title={msg.title} steps={msg.steps} active={msg.active} />
          </div>
        </div>
      );

    case 'video':
      return (
        <div className="msg ai">
          <Logo className="avatar" flat="#FF9C7E" />
          <div className="ai-body">
            <VideoCard
              video={msg.video}
              voiceover={msg.voiceover}
              resolved={msg.resolved}
              onRunAgain={() => h.onRunAgain(msg.id)}
              onRestart={h.onRestart}
            />
          </div>
        </div>
      );
  }
}
