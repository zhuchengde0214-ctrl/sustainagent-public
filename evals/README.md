# SustainAgent Evaluation Harness

这是 SustainAgent 的端到端评估体系。用它可以：
- 跑一组 eval cases 看 agent 在各类场景下表现如何
- 对比不同版本（改了 prompt / 换了 model / 调了 RAG）的指标差异
- 找出主要失败模式，指导下一步优化

## 目录结构

```
evals/
├── README.md                   本文档
├── schema.md                   eval case 的 YAML 字段说明
├── BASELINE_OBSERVATIONS.md    baseline 跑出来后发现的结构性问题清单
├── cases/                      eval cases（YAML）
│   ├── 01_kb_rag.yaml          知识库问答（7 条）
│   ├── 02_lca_pcr.yaml         LCA / PCF 计算（7 条）
│   ├── 03_file_retrieval.yaml  文件检索（7 条）
│   ├── 04_plain_chat.yaml      闲聊 / 记忆（7 条）
│   ├── 05_compound.yaml        多步复合查询（7 条）
│   ├── 06_boundary.yaml        边界 / 拒绝 case（7 条）
│   └── 07_multi_turn.yaml      多轮对话 / referent resolution（7 条）
├── runner.py                   跑 eval cases，收集原始结果
├── judge.py                    LLM-as-judge 打质量分
├── aggregate.py                聚合成 CSV + markdown 报告
└── results/                    输出目录（gitignored）
    └── <timestamp>/
        ├── raw.json            runner 输出
        ├── judged.json         judge 打分后
        ├── metrics.csv         扁平化指标表
        └── report.md           baseline 报告
```

## 使用方式

### 1. Dry run — 看会跑哪些 case

```bash
python -m evals.runner --dry-run
python -m evals.runner --dry-run --category kb_rag
```

### 2. 跑 runner — 让 agent 执行所有 case

```bash
# 全量（约 49 个 case，估计 10-20 分钟，视 Bedrock 延迟）
python -m evals.runner

# 只跑某一类
python -m evals.runner --category kb_rag

# 只跑某一条（调试用）
python -m evals.runner --id kb_rag_001
```

输出到 `evals/results/<timestamp>/raw.json`。

### 3. LLM-as-judge 打分

```bash
python -m evals.judge evals/results/<timestamp>/raw.json
```

输出到同目录 `judged.json`。Judge 默认用 `us.anthropic.claude-sonnet-4-6`，可用环境变量 `JUDGE_MODEL_ID` 覆盖。

### 4. 聚合报告

```bash
python -m evals.aggregate evals/results/<timestamp>/judged.json
```

输出 `metrics.csv` + `report.md`。

### 一条命令跑完全流程

```bash
TS=$(date +%Y%m%d_%H%M%S) && \
python -m evals.runner --output-dir evals/results/$TS && \
python -m evals.judge evals/results/$TS/raw.json && \
python -m evals.aggregate evals/results/$TS/judged.json && \
echo "=== Report ===" && cat evals/results/$TS/report.md
```

## Case 分类说明

| 类别 | N | 主要测什么 |
|---|---|---|
| kb_rag | 7 | 知识库问答，planner 选 kb_rag 的能力 |
| lca_pcr | 7 | LCA 计算路由，参数（product/boundary/region）传递 |
| file_retrieval | 7 | 文件检索路由，和 kb_rag 区分 |
| plain_chat | 7 | 闲聊 / 兜底能力，不误触业务 skill |
| compound | 7 | 复合查询，能产出多步 plan 且顺序正确 |
| boundary | 7 | 越界请求的拒绝、无意义输入的处理 |
| multi_turn | 7 | 多轮 referent resolution / 记忆召回 |

## 指标说明

### 规则项（rule_checks，代码判断）

| 指标 | 含义 |
|---|---|
| `route_ok` | planner 是否选对了 skill 序列 |
| `must_include_hits/total` | 答案是否覆盖了期望的关键信息点 |
| `must_not_include_violations` | 答案是否出现了不应该有的内容（防幻觉） |
| `referent_ok` | multi-turn 中代词是否被正确解析成实体 |
| `replan_ok` | replan 行为是否符合预期 |
| `within_loop_budget` | loop_count 是否在上限内 |
| `within_latency_budget` | 延迟是否在上限内 |

### LLM-as-judge 分（1-5 分）

| 维度 | 含义 |
|---|---|
| accuracy | 答案准确性，无幻觉 |
| completeness | 是否完整覆盖用户问题 |
| format | 格式清晰度 |

### Pass 判定

一个 turn `pass=True` 当且仅当：
- 所有 rule_checks 通过
- LLM judge 三维度平均分 ≥ 3.5

## 怎么加一条新 case

1. 在对应的 `cases/0X_<category>.yaml` 里 append 一条。
2. `python -m evals.runner --id <new_case_id>` 跑一条烟测。
3. 看 `raw.json` 里输出是否符合预期。
4. 如果路由错了或者 must_include 没命中，这就是一条有价值的 failing case —— 记下来，作为后续优化的 target。

## 重要备注

1. **不要在 CI 里跑全量 eval** — 会花 Bedrock 预算。本地开发时跑。
2. **eval 里 session_id 都带 `eval_` 前缀**，避免污染真实用户的记忆数据。
3. **runner 在每个 case 开始时会 `session.clear()`**，保证 case 间独立。多轮 case 内部共享 session。
4. **知识库为空时**大部分 kb_rag case 会走 LLM fallback —— 依然应该给出合理答案（LLM-as-judge 的 prompt 里有特殊说明："如实说明暂无资料" 属于正确行为）。
5. **stub skill**（lca_pcr / customer_growth）返回 "Data source not connected yet"，baseline 主要测路由准确性。接真实数据源后重跑即可看到质量提升。

## 下一步

baseline 跑出来后：
1. 看 `report.md` 的 "Failures" 段，理解主要失败模式。
2. 对照 `BASELINE_OBSERVATIONS.md` 的结构性问题。
3. 选一个优化方向做（Provider 抽象、BM25 持久化、prompt 调优等），改完重跑 eval，出 before/after 对比。
4. 每次对比的数据都是简历上一条实实在在的 bullet point。
