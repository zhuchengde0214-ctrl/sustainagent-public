import { useCallback, useRef, useState } from "react";
import type { NodeEvent, TraceEntry } from "../types";

const API = import.meta.env.VITE_API_URL ?? "";

interface UseSSEReturn {
  nodes: NodeEvent[];
  answer: string;
  trace: TraceEntry[];
  loading: boolean;
  error: string | null;
  send: (query: string, sessionId: string) => void;
  cancel: () => void;
}

export function useSSE(): UseSSEReturn {
  const [nodes, setNodes] = useState<NodeEvent[]>([]);
  const [answer, setAnswer] = useState("");
  const [trace, setTrace] = useState<TraceEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const cancel = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setLoading(false);
  }, []);

  const send = useCallback((query: string, sessionId: string) => {
    cancel();
    setNodes([]);
    setAnswer("");
    setTrace([]);
    setError(null);
    setLoading(true);

    const ctrl = new AbortController();
    abortRef.current = ctrl;

    fetch(`${API}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, session_id: sessionId }),
      signal: ctrl.signal,
    })
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const reader = res.body?.getReader();
        if (!reader) throw new Error("No response body");

        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });

          const lines = buffer.split("\n");
          buffer = lines.pop() ?? "";

          let eventType = "";
          for (const line of lines) {
            if (line.startsWith("event: ")) {
              eventType = line.slice(7).trim();
            } else if (line.startsWith("data: ") && eventType) {
              try {
                const data = JSON.parse(line.slice(6));
                if (eventType === "node") {
                  setNodes((prev) => [...prev, data as NodeEvent]);
                } else if (eventType === "answer") {
                  setAnswer(data.content);
                } else if (eventType === "trace") {
                  setTrace(data as TraceEntry[]);
                } else if (eventType === "error") {
                  setError(data.message);
                }
              } catch {
                // skip malformed JSON
              }
              eventType = "";
            }
          }
        }
        setLoading(false);
      })
      .catch((err) => {
        if (err.name !== "AbortError") {
          setError(err.message);
          setLoading(false);
        }
      });
  }, [cancel]);

  return { nodes, answer, trace, loading, error, send, cancel };
}
