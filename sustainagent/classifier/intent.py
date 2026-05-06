"""
Intent Classification using Qwen2.5-1.5B-Instruct or Bedrock Claude.
"""
import json
import os
import re
from typing import Dict, List, Tuple

import boto3

try:
    from transformers import pipeline as _hf_pipeline
except ImportError:
    _hf_pipeline = None


class IntentClassifier:
    _pipeline_cache: dict = {}
    _bedrock_cache: dict = {}

    def __init__(self):
        self.model_name = "Qwen/Qwen2.5-1.5B-Instruct"
        self.backend = os.getenv("INTENT_MODEL_BACKEND", "bedrock").strip().lower()
        self.bedrock_region = os.getenv("BEDROCK_REGION", "us-east-1")
        self.bedrock_model_id = os.getenv("INTENT_BEDROCK_MODEL_ID", "us.anthropic.claude-sonnet-4-6")

        self.label_to_route = {
            "retrieve_document": "file_retrieval",
            "answer_from_knowledge": "kb_rag",
            "run_environmental_calculation": "lca_pcr",
            "analyze_business_metrics": "customer_growth",
            "create_new_skill": "skill_writer",
            "unknown": "unknown",
        }
        self.legacy_label_aliases = {
            "kb_rag": "answer_from_knowledge",
            "file_retrieval": "retrieve_document",
            "lca_pcr_calculation": "run_environmental_calculation",
            "customer_growth": "analyze_business_metrics",
        }
        self.label_descriptions = {
            "retrieve_document": "find, open, locate, fetch, or send a file/document",
            "answer_from_knowledge": "answer a knowledge question, explain a concept",
            "run_environmental_calculation": "calculate LCA, PCF, carbon footprint, CO2e",
            "analyze_business_metrics": "analyze revenue, sales, growth, pipeline",
            "create_new_skill": "request a new capability or tool",
            "unknown": "insufficient signal, mixed intent, greeting-only, or out-of-scope",
        }
        self.valid_labels = list(self.label_to_route.keys())

        if self.backend == "bedrock":
            bedrock_key = self.bedrock_region
            if bedrock_key not in IntentClassifier._bedrock_cache:
                try:
                    IntentClassifier._bedrock_cache[bedrock_key] = boto3.client(
                        "bedrock-runtime", region_name=self.bedrock_region,
                    )
                except Exception as error:
                    IntentClassifier._bedrock_cache[bedrock_key] = None
            self.bedrock_client = IntentClassifier._bedrock_cache[bedrock_key]
            self.llm = None
        else:
            if self.model_name not in IntentClassifier._pipeline_cache:
                try:
                    if _hf_pipeline is None:
                        raise ImportError("transformers not installed")
                    IntentClassifier._pipeline_cache[self.model_name] = _hf_pipeline(
                        "text-generation", model=self.model_name, device_map="auto",
                    )
                except Exception:
                    IntentClassifier._pipeline_cache[self.model_name] = None
            self.llm = IntentClassifier._pipeline_cache[self.model_name]
            self.bedrock_client = None

    def _normalize_label(self, label: str) -> str:
        candidate = (label or "").strip().lower()
        if candidate in self.label_to_route:
            return candidate
        return self.legacy_label_aliases.get(candidate, "unknown")

    def _detect_chitchat_or_weak_signal(self, query: str) -> str | None:
        text = re.sub(r"\s+", " ", (query or "").strip().lower())
        if text in {"hi", "hello", "hey", "yo", "sup", "hola", "bonjour"}:
            return "greeting_only"
        if any(re.match(p, text) for p in [r"^help$", r"^test$"]):
            return "weak_signal"
        if any(re.search(p, text) for p in [r"how are you", r"what'?s up", r"who are you", r"what is the weather"]):
            return "chitchat"
        return None

    def _matched_intent_buckets(self, query: str) -> List[str]:
        text = (query or "").lower()
        patterns = {
            "retrieve_document": [r"\b(find|locate|open|fetch|send me|where is|document|doc|pdf|file|version)\b"],
            "answer_from_knowledge": [r"\b(what is|what does|explain|definition|difference|why)\b"],
            "run_environmental_calculation": [r"\b(calc|calculate|calculation|estimate|pcf|lca|co2e|carbon footprint|emission)\b"],
            "analyze_business_metrics": [r"\b(revenue|sales|pipeline|growth|yoy|trend|conversion|segment|customer)\b"],
        }
        return [bucket for bucket, pats in patterns.items() if any(re.search(p, text) for p in pats)]

    def _detect_mixed_intent(self, query: str) -> str | None:
        matched = self._matched_intent_buckets(query)
        if len(matched) < 2:
            return None
        text = (query or "").lower()
        if any(re.search(p, text) for p in [r"\band\b", r"\bthen\b", r"\balso\b", r"\bfurthermore\b", r"\badditionally\b"]):
            return f"mixed_intent:{','.join(matched)}"
        return None

    def _detect_new_skill_request(self, query: str) -> bool:
        text = re.sub(r"\s+", " ", (query or "").strip().lower())
        patterns = [
            r"\b(add|build|create|make|write|implement|develop)\b.{0,30}\b(skill|tool|feature|capability|integration|function)\b",
            r"\b(new|custom)\b.{0,20}\b(skill|tool|feature|capability)\b",
            r"\bi need a (tool|skill|feature|way) (to|that)\b",
            r"\bcan you (add|build|create|implement)\b",
            r"\bdoesn'?t exist yet\b",
            r"\bnot supported yet\b",
        ]
        return any(re.search(p, text) for p in patterns)

    def _guardrail_unknown(self, query: str) -> str | None:
        return self._detect_chitchat_or_weak_signal(query) or self._detect_mixed_intent(query)

    def _extract_label(self, raw_text: str) -> str:
        text = (raw_text or "").strip().lower()
        normalized = self._normalize_label(text)
        if normalized != "unknown":
            return normalized
        try:
            match = re.search(r"\{[\s\S]*?\}", text)
            if match:
                data = json.loads(match.group(0))
                candidate = self._normalize_label(str(data.get("label", "")))
                if candidate != "unknown":
                    return candidate
        except Exception:
            pass
        for label in self.valid_labels:
            if re.search(rf"\b{re.escape(label)}\b", text):
                return label
        for legacy_label, normalized_label in self.legacy_label_aliases.items():
            if re.search(rf"\b{re.escape(legacy_label)}\b", text):
                return normalized_label
        return "unknown"

    def _classify_with_bedrock(self, query: str, label_block: str) -> str:
        if self.bedrock_client is None:
            raise RuntimeError("Bedrock client unavailable")
        system_prompt = "You are an intent classifier. Output exactly one label token from the allowed set."
        user_prompt = (
            f"Choose exactly one label from this list:\n{', '.join(self.valid_labels)}\n\n"
            f"Label definitions:\n{label_block}\n\nUser query: \"{query}\"\n\nReturn only the label."
        )
        body = {
            "anthropic_version": "bedrock-2023-05-31", "max_tokens": 32,
            "system": system_prompt, "messages": [{"role": "user", "content": user_prompt}],
        }
        response = self.bedrock_client.invoke_model(
            modelId=self.bedrock_model_id, body=json.dumps(body), contentType="application/json",
        )
        result = json.loads(response["body"].read())
        return result["content"][0]["text"].strip()

    def classify(self, query: str) -> Tuple[str, float, Dict, str]:
        if self.backend == "bedrock" and self.bedrock_client is None:
            return "unknown", 0.0, {}, "Bedrock unavailable"
        if self.backend != "bedrock" and self.llm is None:
            return "unknown", 0.0, {}, "LLM unavailable"

        guardrail_reason = self._guardrail_unknown(query)
        if guardrail_reason:
            return "unknown", 0.0, {}, f"guardrail -> unknown ({guardrail_reason})"
        if self._detect_new_skill_request(query):
            return "skill_writer", 1.0, {}, "pattern -> create_new_skill"

        label_block = "\n".join(f"  {l}: {d}" for l, d in self.label_descriptions.items())
        try:
            if self.backend == "bedrock":
                raw_text = self._classify_with_bedrock(query, label_block)
                source = f"bedrock:{self.bedrock_model_id}"
            else:
                messages = [
                    {"role": "system", "content": "You are an intent classifier. Output exactly one label token."},
                    {"role": "user", "content": (
                        f"Choose exactly one label from this list:\n{', '.join(self.valid_labels)}\n\n"
                        f"Label definitions:\n{label_block}\n\nUser query: \"{query}\"\n\nReturn only the label."
                    )},
                ]
                output = self.llm(messages, max_new_tokens=16, do_sample=False, return_full_text=False)
                generated = output[0].get("generated_text", "")
                raw_text = generated[-1].get("content", "").strip() if isinstance(generated, list) else str(generated).strip()
                source = self.model_name

            label = self._extract_label(raw_text)
            route = self.label_to_route[label]
            confidence = 1.0 if route != "unknown" else 0.0
            return route, confidence, {}, f"{source} -> {label}"
        except Exception as error:
            return "unknown", 0.0, {}, f"Classification error: {error}"
