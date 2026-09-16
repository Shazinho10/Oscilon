import { useState } from 'react';
import Logo from './Logo';
import type { ChatRecord } from '../lib/api'

// interface SidebarProps {
//   onNew: () => void;
//   onHistoryClick: (sessionId: string) => void;
// }

interface SidebarProps {
  sessions: ChatRecord[];
  activeId: string | null;
  onNew: () => void;
  onHistoryClick: (id: string) => void
  onDeleteClick: (id: string) => void
}

// const RECENT_SESSIONS = [
//   { id: 'session_1', title: "Newton's 3rd Law" },
//   { id: 'session_2', title: "Photosynthesis, 60s" },
// ]

// const RECENT = [
//   "Newton's 3rd law",
//   'Photosynthesis, 60s',
//   'How a transformer reads',
//   "Bernoulli's principle",
//   'Supply and demand curves',
// ];

export default function Sidebar({ sessions, activeId, onNew, onHistoryClick, onDeleteClick }: SidebarProps) {
  // Which history item looks selected. Only this component cares, so the
  // memory lives HERE and not up in App. Keep state as low as it can go.

  return (
    <aside className="side">
      <div className="brand">
        <Logo className="mark" gradientId="g1" />
        <div>
          <div className="brand-name">Oscilon</div>
          <div className="brand-tag">Concept → video</div>
        </div>
      </div>

      <button className="newbtn" onClick={onNew}>
        <svg width="15" height="15" viewBox="0 0 16 16" fill="none">
          <path d="M8 3v10M3 8h10" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
        </svg>
        New video
      </button>

      <div>
        <div className="side-label">Recent</div>
        <div className="hist">
          {sessions.map((session) => (
            <button
              key={session.id}
              className={session.id === activeId ? 'on' : ''}
              onClick={() => {
                onHistoryClick(session.id);
              }}
              style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', width: '100%' }}
            >
              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                {session.title}
              </span>
              <div
                onClick={(e) => {
                  e.stopPropagation(); // Prevents loading the chat when you click delete
                  onDeleteClick(session.id);
                }}
                title="Delete Chat"
                className="delete-chat-btn"
                style={{ padding: '0 4px', fontSize: '14px', opacity: 0.6, cursor: 'pointer' }}
                onMouseEnter={(e) => (e.currentTarget.style.opacity = '1')}
                onMouseLeave={(e) => (e.currentTarget.style.opacity = '0.6')}
              >
                ✕
              </div>
            </button>
          ))}
          {sessions.length === 0 && <div className="empty">No recent videos</div>}
        </div>
      </div>

      <div className="legend">
        <div className="side-label" style={{ paddingLeft: 0 }}>
          Key
        </div>
        <div className="row">
          <span className="sw u" /> You decide
        </div>
        <div className="row">
          <span className="sw o" /> Oscilon makes
        </div>
      </div>
    </aside>
  );
}
