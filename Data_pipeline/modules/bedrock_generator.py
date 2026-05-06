"""
Bedrock Flowchart JSON Generator Module

Encapsulates AWS Bedrock API calls for flowchart analysis and JSON generation.
"""

import os
import json
import base64
import re
import time
from pathlib import Path
from typing import Optional, Dict

# Try to import config from parent directory
try:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent / "bedrock_json_generator"))
    from bedrock_config import (
        BEDROCK_REGION, 
        BEDROCK_MODEL_ID,
        TEMPERATURE, 
        MAX_TOKENS
    )
except ImportError:
    # Fallback defaults
    BEDROCK_REGION = os.getenv("AWS_REGION", "us-east-1")
    BEDROCK_MODEL_ID = "anthropic.claude-3-5-sonnet-20240620-v1:0"
    TEMPERATURE = 0.0
    MAX_TOKENS = 4096


class BedrockFlowchartGenerator:
    """Generate structured JSON for flowcharts using AWS Bedrock"""
    
    def __init__(self, temperature: float = None, max_tokens: int = None):
        """
        Initialize Bedrock generator
        
        Args:
            temperature: Model temperature (default 0.0 = deterministic, no hallucination)
            max_tokens: Max tokens (default from config)
        """
        self.temperature = temperature if temperature is not None else TEMPERATURE
        self.max_tokens = max_tokens or MAX_TOKENS
        self.model_id = BEDROCK_MODEL_ID
        self.region = BEDROCK_REGION
        
        # Initialize Bedrock client
        self._init_client()
    
    def _init_client(self):
        """Initialize AWS Bedrock client with langchain-aws"""
        try:
            from langchain_aws import ChatBedrock
            
            self.client = ChatBedrock(
                region_name=self.region,
                model_id=self.model_id,
                model_kwargs=dict(
                    temperature=self.temperature, 
                    max_tokens=self.max_tokens
                ),
            )
        except ImportError as e:
            raise ImportError(
                "Please install required packages: pip install langchain-aws boto3"
            ) from e
    
    def encode_image(self, image_path: str) -> str:
        """Encode image to base64"""
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode('utf-8')
    
    def get_architecture_prompt(self) -> str:
        """Generate architecture diagram analysis prompt"""
        return """You are an expert system architecture analyzer using Claude 3.5 Sonnet.

Given the attached architecture diagram, do the following in order:

STEP 1 — Layer Identification
Identify and list the architectural layers present in the diagram.
For each layer, assign exactly one of the following types:
• FOUNDATION: Infrastructure, base services, technical foundation (e.g., cloud services, databases, OSS base)
• ENABLEMENT: Cross-cutting services that enable other layers (e.g., authentication, identity, data verification)
• CORE: Core business logic and domain-independent services (e.g., main application logic, orchestration)
• DOMAIN: Domain-specific services and business capabilities (e.g., specific metrics, domain logic)
• CONSUMER: User-facing applications and interfaces (e.g., UIs, external APIs, client apps)

STEP 2 — Component Extraction
For each layer identified in STEP 1, list all components/nodes.
For each node:
• id: Unique identifier (e.g., N1, N2, ...)
• name: Component name
• layer_type: One of [FOUNDATION, ENABLEMENT, CORE, DOMAIN, CONSUMER]
• description: Brief description of the component's purpose

STEP 3 — Relationship Identification
Identify all relationships between components.
For each relationship:
• from: Source node id
• to: Target node id
• relation: One of [contains, depends_on, enabled_by, consumes, interoperates_with, provides_data_to, receives_data_from]
• label: Optional description of the relationship

STEP 4 — Validation
Ensure:
• All nodes have valid layer_type
• All relationships reference existing node ids
• Direction is top-down (TD) for hierarchical diagrams

STEP 5 — JSON Output
Output ONLY valid JSON in this exact format:

```json
{
  "schema_version": "1.0",
  "graph": {
    "direction": "TD",
    "nodes": [
      {
        "id": "N1",
        "name": "Component Name",
        "layer_type": "FOUNDATION",
        "description": "Component description"
      }
    ],
    "edges": [
      {
        "from": "N1",
        "to": "N2",
        "relation": "depends_on",
        "label": "Optional label"
      }
    ]
  },
  "validation_summary": {
    "layers_identified": ["FOUNDATION", "ENABLEMENT"],
    "node_count_by_layer": {
      "FOUNDATION": 1,
      "ENABLEMENT": 1
    },
    "validation_passed": true,
    "issues_found": []
  },
  "notes": [
    "Any relevant observations about the diagram"
  ],
  "metadata": {
    "direction": "TD",
    "complexity": "medium"
  }
}
```

CRITICAL RULES:
1. Output ONLY the JSON block, nothing else
2. Ensure all JSON is valid and properly escaped
3. Use double quotes for all strings
4. All node ids must be unique
5. All edge references must point to existing node ids
6. Every node must have a layer_type from the allowed list
"""
    
    def analyze_image(self, image_path: str) -> Optional[Dict]:
        """
        Analyze flowchart image and generate structured JSON
        
        Args:
            image_path: Path to image file
            
        Returns:
            Dict with graph structure or None if failed
        """
        try:
            start_time = time.time()
            
            from langchain_core.messages import HumanMessage
            
            base64_image = self.encode_image(image_path)
            
            # Detect image format
            ext = Path(image_path).suffix.lower()
            media_type = {
                '.jpg': 'image/jpeg',
                '.jpeg': 'image/jpeg',
                '.png': 'image/png',
                '.gif': 'image/gif',
                '.webp': 'image/webp'
            }.get(ext, 'image/jpeg')
            
            message = HumanMessage(
                content=[
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": base64_image,
                        },
                    },
                    {
                        "type": "text",
                        "text": self.get_architecture_prompt()
                    }
                ]
            )
            
            response = self.client.invoke([message])
            elapsed = time.time() - start_time
            
            # Extract JSON from response
            result = self._extract_json(response.content)
            
            if result:
                print(f"✅ Bedrock analysis complete ({elapsed:.2f}s)")
            else:
                print(f"❌ Failed to extract JSON from response ({elapsed:.2f}s)")
            
            return result
            
        except Exception as e:
            print(f"❌ Bedrock API error: {e}")
            return None
    
    def _extract_json(self, text: str) -> Optional[Dict]:
        """Extract JSON object from API response"""
        # Try to find JSON in code block
        json_match = re.search(r'```(?:json)?\s*({.*?})\s*```', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass
        
        # Try to find JSON directly
        json_match = re.search(r'{.*}', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass
        
        return None


# Convenience function for simple usage
def generate_flowchart_json(image_path: str) -> Optional[Dict]:
    """
    Generate flowchart JSON from image (convenience function)
    
    Args:
        image_path: Path to flowchart image
        
    Returns:
        Dict with graph structure or None if failed
    """
    generator = BedrockFlowchartGenerator()
    return generator.analyze_image(image_path)
