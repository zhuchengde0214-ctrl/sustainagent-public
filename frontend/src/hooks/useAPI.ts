import { useCallback, useEffect, useState } from "react";
import type { Session, Message, DocumentInfo } from "../types";

const API = import.meta.env.VITE_API_URL ?? "";

async function json<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API}${url}`, init);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

/* ── Sessions ──────────────────────────────────────────────── */

export function useSessions() {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      setSessions(await json<Session[]>("/api/sessions"));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const create = useCallback(async () => {
    const s = await json<Session>("/api/sessions", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
    await refresh();
    return s.session_id;
  }, [refresh]);

  const remove = useCallback(async (id: string) => {
    await json(`/api/sessions/${id}`, { method: "DELETE" });
    await refresh();
  }, [refresh]);

  return { sessions, loading, refresh, create, remove };
}

/* ── Messages ──────────────────────────────────────────────── */

export function useMessages(sessionId: string) {
  const [messages, setMessages] = useState<Message[]>([]);

  const refresh = useCallback(async () => {
    if (!sessionId) return;
    setMessages(await json<Message[]>(`/api/sessions/${sessionId}/messages`));
  }, [sessionId]);

  useEffect(() => { refresh(); }, [refresh]);

  return { messages, refresh };
}

/* ── Documents ─────────────────────────────────────────────── */

export function useDocuments() {
  const [docs, setDocs] = useState<DocumentInfo[]>([]);

  const refresh = useCallback(async () => {
    setDocs(await json<DocumentInfo[]>("/api/documents"));
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  const upload = useCallback(async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    await fetch(`${API}/api/documents/upload`, { method: "POST", body: form });
    await refresh();
  }, [refresh]);

  const remove = useCallback(async (filename: string) => {
    await json(`/api/documents/${filename}`, { method: "DELETE" });
    await refresh();
  }, [refresh]);

  return { docs, refresh, upload, remove };
}
