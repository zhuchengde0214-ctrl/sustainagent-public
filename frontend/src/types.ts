export interface Session {
  session_id: string;
  title: string;
  message_count: number;
}

export interface Message {
  role: "user" | "assistant";
  content: string;
  metadata: Record<string, unknown>;
  timestamp: string;
}

export interface NodeEvent {
  node: string;
  key: string;
  label: string;
  // planner
  plan?: { skill: string; params: Record<string, unknown>; reason: string }[];
  loop_count?: number;
  // validator
  passed?: boolean;
  errors?: string[];
  forced_pass?: boolean;
  force_reason?: string;
  // executor
  steps?: { skill: string; success: boolean }[];
  // evaluator
  result?: string;
  reason?: string;
  replan?: boolean;
  // context
  doc_count?: number;
}

export interface TraceEntry {
  node: string;
  decision: string;
  reason?: string;
  skills?: string[];
  reasons?: string[];
  errors?: string[];
  loop_count?: number;
  is_replan?: boolean;
  forced_pass?: boolean;
  force_reason?: string;
  replan?: boolean;
  timestamp: string;
}

export interface DocumentInfo {
  filename: string;
  pages: string | number;
  chunks: string | number;
}
