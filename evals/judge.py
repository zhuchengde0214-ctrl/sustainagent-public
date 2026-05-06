"""LLM-as-judge — 给 eval runner 产出的 raw.json 打质量分。

用法：
    python -m evals.judge evals/results/<ts>/raw.json

输出：
    同目录 judged.json —— 每个 turn 增加 llm_scores 字段（accuracy/completeness/format 1-5）。

Judge 模型：默认 us.anthropic.claude-sonnet-4-6（可通过 JUDGE_MODEL_ID 覆盖）。
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

import boto3

logger = logging.getLogger("evals.judge")
logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s %(message)s")

_JUDGE_MODEL_ID = os.getenv("JUDGE_MODEL_ID", "us.anthropic.claude-sonnet-4-6")
_REGION = os.getenv("BEDROCK_REGION", "us-east-1")

_JUDGE_SYSTEM = """你是一个 agent 输出评估员。

给定用户的原始查询、agent 产出的答案、以及评估参考标准，你需要从三个维度各打 1-5 分：

1. accuracy（准确性）：答案是否准确、没有幻觉、没有事实错误
  - 5=完全准确；4=有小瑕疵；3=基本对有偏差；2=有明显错误；1=严重错误或幻觉
2. completeness（完整性）：是否覆盖了用户问题的关键方面
  - 5=全面完整；4=基本完整；3=缺少次要方面；2=缺少重要方面；1=答非所问
3. format（可读性）：格式是否清晰、组织是否合理
  - 5=清晰易读；4=可读性好；3=一般；2=较乱；1=难以理解

特殊情况：
- 如果知识库不包含相关信息，agent 如实说明"暂无相关资料"属于 accuracy=5 的正确行为（不要因为没给出具体数字就扣分）
- 如果 agent 礼貌拒绝超出能力范围的请求，也属于 accuracy=5 的正确行为
- 如果 agent 明显编造信息（如编造不存在的法规条款、虚构具体数值），accuracy 应该 ≤2

只输出 JSON，不要其它文本：
{"accuracy": N, "completeness": N, "format": N, "reasoning": "一句话说明扣分点（如果有）"}"""


def _bedrock():
    return boto3.client("bedrock-runtime", region_name=_REGION)


def _call_judge(user_msg: str) -> str:
    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": 512,
        "system": _JUDGE_SYSTEM,
        "messages": [{"role": "user", "content": user_msg}],
    }
    response = _bedrock().invoke_model(
        modelId=_JUDGE_MODEL_ID,
        body=json.dumps(body),
        contentType="application/json",
    )
    result = json.loads(response["body"].read())
    return result["content"][0]["text"]


def _parse_judge(raw: str) -> dict | None:
    """尝试把 judge 输出解析成 {accuracy, completeness, format, reasoning}."""
    try:
        parsed = json.loads(raw.strip())
        if isinstance(parsed, dict):
            return parsed
    except (json.JSONDecodeError, TypeError):
        pass
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(0))
        except (json.JSONDecodeError, TypeError):
            return None
    return None


def _judge_turn(query: str, final_answer: str, judge_criteria: list[str]) -> dict:
    """对一个 turn 调 LLM 评分."""
    criteria_block = "\n".join(f"- {c}" for c in judge_criteria) if judge_criteria else "(无额外标准)"
    user_msg = (
        f'用户查询：\n"{query}"\n\n'
        f"Agent 答案：\n{final_answer}\n\n"
        f"评估标准（可参考）：\n{criteria_block}"
    )
    try:
        raw = _call_judge(user_msg)
    except Exception as e:
        logger.exception("Judge call failed")
        return {
            "accuracy": 0, "completeness": 0, "format": 0,
            "reasoning": f"judge call failed: {e}",
            "error": True,
        }
    parsed = _parse_judge(raw)
    if parsed is None:
        return {
            "accuracy": 0, "completeness": 0, "format": 0,
            "reasoning": f"parse failed: raw={raw[:200]}",
            "error": True,
        }
    # 确保三个分数存在
    for k in ("accuracy", "completeness", "format"):
        parsed.setdefault(k, 0)
    parsed.setdefault("reasoning", "")
    return parsed


def judge_file(raw_path: Path, sleep_between: float = 0.5) -> Path:
    results = json.loads(raw_path.read_text(encoding="utf-8"))
    for case in results:
        if "turns" not in case:
            continue
        for turn in case["turns"]:
            if "error" in turn:
                continue
            query = turn.get("query", "")
            final_answer = turn.get("final_answer", "")
            judge_criteria = turn.get("judge_criteria") or []
            print(f"  judging {case['id']} turn {turn['turn_index']} ...")
            scores = _judge_turn(query, final_answer, judge_criteria)
            turn["llm_scores"] = scores
            if sleep_between:
                time.sleep(sleep_between)

    out_path = raw_path.parent / "judged.json"
    out_path.write_text(
        json.dumps(results, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return out_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("raw_path", help="path to raw.json from runner")
    parser.add_argument("--sleep", type=float, default=0.5, help="sleep between API calls (rate-limit safety)")
    args = parser.parse_args()

    raw_path = Path(args.raw_path)
    if not raw_path.exists():
        print(f"Not found: {raw_path}", file=sys.stderr)
        sys.exit(1)

    out = judge_file(raw_path, sleep_between=args.sleep)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
