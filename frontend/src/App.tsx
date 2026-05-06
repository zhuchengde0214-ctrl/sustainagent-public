import { useCallback, useEffect, useState } from "react";
import SessionSidebar from "./components/SessionSidebar";
import ChatPanel from "./components/ChatPanel";
import DocumentUploader from "./components/DocumentUploader";
import { useSessions, useMessages, useDocuments } from "./hooks/useAPI";
import { useSSE } from "./hooks/useSSE";
import "./App.css";

export default function App() {
  const { sessions, refresh: refreshSessions, create: createSession, remove: removeSession } = useSessions();
  const { docs, upload, remove: removeDoc } = useDocuments();
  const [activeSession, setActiveSession] = useState("");
  const { messages, refresh: refreshMessages } = useMessages(activeSession);
  const sse = useSSE();

  // Auto-select first session
  useEffect(() => {
    if (!activeSession && sessions.length > 0) {
      setActiveSession(sessions[0].session_id);
    }
  }, [sessions, activeSession]);

  const handleNewChat = useCallback(async () => {
    const id = await createSession();
    setActiveSession(id);
  }, [createSession]);

  const handleDelete = useCallback(async (id: string) => {
    await removeSession(id);
    if (id === activeSession) {
      setActiveSession("");
    }
  }, [removeSession, activeSession]);

  const handleSelect = useCallback((id: string) => {
    setActiveSession(id);
  }, []);

  const handleSend = useCallback((query: string) => {
    if (!activeSession) return;
    sse.send(query, activeSession);
  }, [activeSession, sse]);

  // Refresh messages when SSE completes
  useEffect(() => {
    if (!sse.loading && sse.answer) {
      refreshMessages();
      refreshSessions();
    }
  }, [sse.loading, sse.answer, refreshMessages, refreshSessions]);

  return (
    <div className="app">
      <SessionSidebar
        sessions={sessions}
        activeId={activeSession}
        onSelect={handleSelect}
        onCreate={handleNewChat}
        onDelete={handleDelete}
      />

      <ChatPanel
        messages={messages}
        nodes={sse.nodes}
        streamAnswer={sse.answer}
        trace={sse.trace}
        loading={sse.loading}
        error={sse.error}
        onSend={handleSend}
      />

      <aside className="right-panel">
        <DocumentUploader docs={docs} onUpload={upload} onDelete={removeDoc} />
      </aside>
    </div>
  );
}
