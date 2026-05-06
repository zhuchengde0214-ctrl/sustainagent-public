---
name: plain_chat
py_call: sustainagent.executors.plain_chat.PlainChatExecutor
description: >
  General-purpose conversational AI with full memory context.
  Handles greetings, follow-up questions, memory recall ("what did we
  discuss?", "do you remember X?"), clarifications, and any query that
  does not fit a specialised skill. Uses session history, retrieved past
  turns, learned facts, and known entities to answer in context.

fallback_llm: false
---

# Plain Chat Skill

Catch-all skill for general conversation and memory-related queries.

## Dispatch

`py_call: sustainagent.executors.plain_chat.PlainChatExecutor`

The executor reads `memory_context` (populated by `memory_read_node`) and
injects the following into the LLM prompt:

| Source | Content |
|--------|---------|
| `recent_context` | Last 3 turns formatted as Q/A pairs |
| `retrieved_turns` | Semantically relevant past turns (bi-encoder) |
| `facts` | Learned key-value facts for this session |
| `entities` | Named entities (products, materials, etc.) |

## When the planner should use this skill

- User asks about previous conversation ("what did we talk about?")
- User asks a general question not covered by other skills
- User greets or makes small talk that still deserves a real response
- Follow-up questions that need history but no calculation or document search
