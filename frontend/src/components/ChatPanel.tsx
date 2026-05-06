import { useEffect, useRef, useState } from "react";
import type { Message, NodeEvent, TraceEntry } from "../types";
import { PipelineProgress, TracePanel } from "./TraceViewer";

interface Props {
  messages: Message[];
  nodes: NodeEvent[];
  streamAnswer: string;
  trace: TraceEntry[];
  loading: boolean;
  error: string | null;
  onSend: (query: string) => void;
}

export default function ChatPanel({ messages, nodes, streamAnswer, trace, loading, error, onSend }: Props) {
  const [input, setInput] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);
  const [expandedTrace, setExpandedTrace] = useState<number | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, nodes, streamAnswer]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = input.trim();
    if (!q || loading) return;
    setInput("");
    onSend(q);
  };

  return (
    <main className="chat-panel">
      <div className="messages">
        {messages.map((m, i) => (
          <div key={i} className={`message message-${m.role}`}>
            <div className="message-role">{m.role === "user" ? "You" : "Agent"}</div>
            <div className="message-content">{m.content}</div>
            {m.role === "assistant" && m.metadata?.trace && (
              <button
                className="btn-trace-toggle"
                onClick={() => setExpandedTrace(expandedTrace === i ? null : i)}
              >
                {expandedTrace === i ? "Hide Trace" : "Show Trace"}
              </button>
            )}
            {expandedTrace === i && m.metadata?.trace && (
              <TracePanel trace={m.metadata.trace as TraceEntry[]} />
            )}
          </div>
        ))}

        {/* Live streaming section */}
        {(loading || nodes.length > 0) && (
          <div className="message message-assistant streaming">
            <div className="message-role">Agent</div>
            <PipelineProgress nodes={nodes} loading={loading && !streamAnswer} />
            {streamAnswer && <div className="message-content">{streamAnswer}</div>}
          </div>
        )}

        {error && (
          <div className="message message-error">
            <div className="message-content">Error: {error}</div>
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      <form className="chat-input" onSubmit={handleSubmit}>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask a sustainability question..."
          disabled={loading}
          autoFocus
        />
        <button type="submit" disabled={loading || !input.trim()}>
          Send
        </button>
      </form>
    </main>
  );
}
