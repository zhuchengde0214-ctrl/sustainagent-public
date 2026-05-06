# Baseline 跑出来后发现的问题清单

这份文档记录 eval 跑出来之后发现的结构性问题，供后续优化时查阅。

## 1. Greeting / plain_chat 类 query 的 replan 浪费

**现象**：一句"你好" / "谢谢"也会触发 loop_count=2。

**原因链路**：
1. planner 的 system prompt 里写着"greeting 返回空数组 `[]`"
2. validator 的 `_check_empty_plan` 却说"空计划不行，应该用 plain_chat"
3. planner 第二次才改成 `[plain_chat]`

这是 Ch.5 讲过的 validator-planner 设计冲突的真实表现。

**影响**：
- 每个 greeting 多一次 LLM 调用（成本 + 延迟翻倍）
- replan_rate 看起来高但不是"质量差"造成的

**可行优化**：
- 选项 A：planner prompt 里去掉"空数组"那条规则，统一让 greeting 也走 plain_chat
- 选项 B：validator 空计划不 block，把"plain_chat"当作 default fallback 在 executor 里自动补上
- 选项 C：在 planner 和 validator 之间加一个 "greeting detector"（规则判断），短路不走 LLM planner

选项 A 最简单，应该先试。

## 2. user-upload retrieval 的 warning

**现象**：runner 日志里有：
```
WARNING sustainagent.nodes.context User-upload retrieval failed
(The truth value of an empty array is ambiguous. Use `array.size > 0` to check that an array is not empty.)
```

**定位**：`sustainagent/nodes/context.py` 的 `user_upload_store.search()` 调用有个 numpy 相关的 bug —— 当空检索结果时 `if some_numpy_array:` 触发歧义错误。

**影响**：所有 case 的 context_buildup 阶段 `retrieved_docs` 都是空，planner 少一个信号。

**可行优化**：定位 `rag/store.py` 或 `nodes/context.py` 里对 numpy array 做 truthy 判断的地方，改成 `len(x) > 0` 或 `x is not None and x.size > 0`。

## 3. LangGraph 的 unknown channel warning

**现象**：
```
WARNING langgraph Task memory_write_node with path ('__pregel_pull', 'memory_write_node') wrote to unknown channel branch:to:END, ignoring it.
```

**定位**：`memory_write_node` 里 `goto="END"` 用字符串而非 `from langgraph.graph import END` 常量。

**影响**：不影响功能，但 warning 噪声大。

**可行优化**：`nodes/memory_write.py` 把 `goto="END"` 改成 `goto=END`（import 常量）。
