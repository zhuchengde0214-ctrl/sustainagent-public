"""
AWS Bedrock Configuration

Quick Setup:
1. Ensure AWS credentials are configured (aws configure or IAM role)
2. Adjust settings below if needed
3. Run: python api_mermaid_generator.py
"""

# ============================================================
# AWS Bedrock Settings
# ============================================================

# AWS Region (must support Claude 3.5)
# Supported: us-east-1, us-west-2, eu-central-1, ap-northeast-1
BEDROCK_REGION = "us-east-1"

# Claude Model Selection
BEDROCK_MODEL_ID = "anthropic.claude-3-5-sonnet-20240620-v1:0"

# Diagram Type
# "flowchart" - Process flowcharts with root→method→output→input hierarchy
# "architecture" - System architecture diagrams with layer-based structure
DIAGRAM_TYPE = "architecture"

# Alternative models:
# - "anthropic.claude-3-opus-20240229-v1:0"     # Highest quality, slower, more expensive
# - "anthropic.claude-3-sonnet-20240229-v1:0"   # Balanced, cheaper
# - "anthropic.claude-3-haiku-20240307-v1:0"    # Fastest, cheapest, lower quality

# ============================================================
# Generation Parameters
# ============================================================

# Temperature: 0 = completely deterministic (no hallucination)
# 0 is recommended for production to ensure consistent, accurate outputs
TEMPERATURE = 0.0

# Maximum output tokens
# Increase if generating complex diagrams with many nodes
MAX_TOKENS = 4096

# ============================================================
# Workflow Mode
# ============================================================

# Use LangGraph for multi-step workflows (advanced)
# False: Simple API call (recommended for most cases)
# True: LangGraph workflow (state management, error retry, multi-step)
USE_LANGGRAPH = False
