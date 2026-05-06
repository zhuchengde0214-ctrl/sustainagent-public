import type { Session } from "../types";

interface Props {
  sessions: Session[];
  activeId: string;
  onSelect: (id: string) => void;
  onCreate: () => void;
  onDelete: (id: string) => void;
}

export default function SessionSidebar({ sessions, activeId, onSelect, onCreate, onDelete }: Props) {
  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <h2>SustainAgent</h2>
        <span className="subtitle">Autonomous Planning Agent</span>
      </div>

      <button className="btn btn-new" onClick={onCreate}>
        + New Chat
      </button>

      <div className="session-list">
        {sessions.map((s) => (
          <div
            key={s.session_id}
            className={`session-item ${s.session_id === activeId ? "active" : ""}`}
            onClick={() => onSelect(s.session_id)}
          >
            <div className="session-info">
              <span className="session-title">{s.title}</span>
              {s.message_count > 0 && (
                <span className="session-count">{s.message_count} msg{s.message_count !== 1 ? "s" : ""}</span>
              )}
            </div>
            <button
              className="btn-icon btn-delete"
              onClick={(e) => {
                e.stopPropagation();
                onDelete(s.session_id);
              }}
              title="Delete session"
            >
              &times;
            </button>
          </div>
        ))}
      </div>
    </aside>
  );
}
