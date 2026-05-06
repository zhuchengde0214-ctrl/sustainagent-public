# Eval Case Schema

Eval cases 以 YAML 格式存放在 `evals/cases/*.yaml` 下，每个文件可以包含一组相关 case。

## 单轮 case

```yaml
- id: kb_rag_001                    # 全局唯一 ID
  category: kb_rag                  # 用于按类分桶统计（kb_rag / lca_pcr / file_retrieval / plain_chat / compound / boundary / multi_turn）
  description: 测试 boundary 概念基本解释
  query: "什么是 cradle-to-gate 边界？"
  session_id: eval_kb_001            # 每条 case 用独立 session，避免相互污染

  # 路由期望
  expected_skills: [kb_rag]         # planner 应选的 skill 序列；顺序重要
  expect_empty_plan: false          # true 表示期望 plan 为空（例如 agent 应礼貌拒绝）

  # 内容期望
  must_include:                     # 答案应提到的关键信息点（子串匹配）
    - "upstream"
    - "原材料"
  must_not_include:                 # 不应出现的内容（防幻觉）
    - "cradle-to-grave"

  # 评估提示
  judge_criteria:                   # 传给 LLM judge 的补充说明
    - "准确解释了 cradle-to-gate 的定义"
    - "提到边界起止点"

  # 控制流期望
  expect_replan: false              # 是否期望触发 replan
  max_loop_count: 1                 # loop_count 上限（超过视为异常）
  max_latency_ms: 10000             # 单轮可接受的最大延迟
```

## 多轮 case

多轮 case 用 `turns` 列表，所有 turn 共享同一 session，顺序执行。

```yaml
- id: multi_turn_referent_001
  category: multi_turn
  description: 测试 referent resolution（it 指代前一轮的产品）
  session_id: eval_mt_001

  turns:
    - query: "计算 Makrolon 的 PCF"
      expected_skills: [lca_pcr]
      must_include: ["Makrolon"]

    - query: "那它的 cradle-to-grave 呢？"
      expected_skills: [lca_pcr]
      must_resolve_referent: "Makrolon"   # enriched_query 应把 "它" 替换成 Makrolon
      must_include: ["Makrolon", "cradle-to-grave"]
```

## 字段说明

### 必填

- `id`：唯一 ID，用下划线风格，前缀标注类别。
- `category`：分类 tag，用于聚合统计。
- `query`（单轮）或 `turns`（多轮）：至少要有一个。

### 路由期望（可选）

- `expected_skills`：planner 选 skill 的期望序列。匹配规则：对比 `execution_plan` 里每一步的 `skill` 字段；缺失或多余都算错。
- `expect_empty_plan`：true 表示期望 planner 返回 `[]`（例如"无理要求"）。

### 内容期望（可选）

- `must_include`：`final_answer` 里应包含的子串（大小写不敏感）。
- `must_not_include`：`final_answer` 不应包含的子串。
- `must_resolve_referent`（仅多轮）：检查 `enriched_query` 是否把代词解析成了目标实体。

### 控制流期望（可选）

- `expect_replan`：true 要求 trace 里至少有一次 replan；false 要求没有。
- `max_loop_count`：`loop_count` 的允许上限。
- `max_latency_ms`：单轮执行的延迟上限。

### Judge 辅助（可选）

- `judge_criteria`：文字提示，告诉 LLM judge 额外关注什么维度。

## 评分维度

每条 case 会产出下面几类信号：

| 维度 | 来源 | 类型 |
|---|---|---|
| `route_correct` | 规则对比 expected_skills | bool |
| `must_include_hits` | 规则子串匹配 | N / total |
| `must_not_include_violations` | 规则子串匹配 | int |
| `referent_resolved` | 对比 enriched_query | bool |
| `replan_matches_expectation` | trace 分析 | bool |
| `within_loop_budget` | loop_count 对比 | bool |
| `within_latency_budget` | 延迟对比 | bool |
| `llm_accuracy` | LLM judge | 1-5 |
| `llm_completeness` | LLM judge | 1-5 |
| `llm_format` | LLM judge | 1-5 |

最终 `pass`（bool）= 所有规则项通过 && LLM 平均分 ≥ 3.5。
