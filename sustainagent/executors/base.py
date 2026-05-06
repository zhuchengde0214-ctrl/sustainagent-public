"""
Base Executor — Abstract base class for all executors.

Provides _llm_chat() and _llm_chat_stream() helpers via AWS Bedrock.
"""
import json
from abc import ABC, abstractmethod
from typing import Any, Generator

import boto3

from sustainagent.state import AppState


class BaseExecutor(ABC):

    def __init__(self):
        self._bedrock = None

    @abstractmethod
    def execute(self, state: AppState) -> dict[str, Any]:
        ...

    def _get_bedrock_client(self):
        if self._bedrock is None:
            self._bedrock = boto3.client("bedrock-runtime", region_name="us-east-1")
        return self._bedrock

    def _llm_chat(
        self, system: str, user: str,
        model_id: str = "us.anthropic.claude-sonnet-4-6",
        max_tokens: int = 2048,
    ) -> str:
        client = self._get_bedrock_client()
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens, "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        response = client.invoke_model(
            modelId=model_id, body=json.dumps(body), contentType="application/json",
        )
        result = json.loads(response["body"].read())
        return result["content"][0]["text"]

    def _llm_chat_stream(
        self, system: str, user: str,
        model_id: str = "us.anthropic.claude-sonnet-4-6",
        max_tokens: int = 2048,
    ) -> Generator[str, None, None]:
        client = self._get_bedrock_client()
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens, "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        response = client.invoke_model_with_response_stream(
            modelId=model_id, body=json.dumps(body), contentType="application/json",
        )
        for event in response["body"]:
            chunk = json.loads(event["chunk"]["bytes"])
            if chunk.get("type") == "content_block_delta":
                text = chunk.get("delta", {}).get("text", "")
                if text:
                    yield text
