# AWS Bedrock Integration - Flowchart JSON Generation

This directory contains AWS Bedrock configuration and integration for generating structured JSON from flowchart/architecture diagrams.

## Quick Start

```bash
# Test AWS connection
cd ..
./check_aws_identity.sh

# Process images
python3 run_pipeline.py data_input/your.pdf
```

## Configuration

**Main config**: `bedrock_config.py`

```python
# AWS Bedrock Settings
BEDROCK_REGION = "us-east-1"
BEDROCK_MODEL_ID = "anthropic.claude-3-5-sonnet-20240620-v1:0"

# LLM Parameters
TEMPERATURE = 0.0       # 0 = completely deterministic (no hallucination)
MAX_TOKENS = 4096       # Maximum output length

# Diagram Type
DIAGRAM_TYPE = "architecture"  # "architecture" or "flowchart"
```

### Diagram Types

#### Architecture Mode (5 layers)
- **Layers**: FOUNDATION, ENABLEMENT, CORE, DOMAIN, CONSUMER
- **Relations**: contains, depends_on, enabled_by, consumes, interoperates_with, provides_data_to, receives_data_from
- **Use case**: Complex system architecture diagrams

#### Flowchart Mode (simple hierarchy)
- **Node kinds**: root, method, input, output
- **Relations**: selects, contains
- **Use case**: Simple process flowcharts

## AWS Authentication

### EC2 (Recommended)
IAM role automatically detected - no configuration needed.

### Local Development
```bash
# Option 1: AWS CLI
aws configure

# Option 2: Environment variables
export AWS_ACCESS_KEY_ID=your_key
export AWS_SECRET_ACCESS_KEY=your_secret
export AWS_DEFAULT_REGION=us-east-1

# Option 3: .env file (copy from ../.env.example)
```

For detailed setup, see `../AWS_AUTH_GUIDE.md`.

## Files

| File | Purpose |
|------|---------|  
| `bedrock_config.py` | Main configuration ⭐ |
| `bedrock_api_legacy.py` | Original Bedrock generator (legacy) |
| `test_bedrock_connection.py` | Connection test |
| `README_FLOWCHART.md` | Flowchart processing details |

## API Usage

The main Bedrock API is now in `../modules/bedrock_generator.py`:

```python
from modules import BedrockFlowchartGenerator

generator = BedrockFlowchartGenerator(
    temperature=0.0,
    max_tokens=4096
)

result = generator.analyze_image("flowchart.png")
```

Configuration from `bedrock_config.py` is automatically loaded.

## Testing

```bash
# Test AWS connection
python3 test_bedrock_connection.py

# Test module import
python3 -c "from modules import BedrockFlowchartGenerator; print('OK')"

# Test full pipeline
cd ..
python3 test_flowchart_pipeline.py
```

## Prompt Engineering

The analysis prompt is defined in `../modules/bedrock_generator.py`:

- 5-step analysis process
- Strict JSON schema enforcement
- Node/edge relationship extraction
- Layer classification (for architecture mode)
- Validation summary

For prompt details, see `../ARCHITECTURE_DIAGRAM_PROMPT.md`.

## Prompt Management

All prompt templates are stored in `prompts.py` and imported directly by `bedrock_api_legacy.py`.

**Why `.py` instead of JSON or YAML?**

The prompts in this project contain embedded JSON schema examples with curly braces `{}`, colons `:`, and nested structures. Storing them in alternative formats causes the following problems:

| Format | Problem |
|--------|---------|
| **JSON** | Multi-line strings require `\n` escape sequences throughout, making prompts unreadable and hard to edit. Comments are not supported. |
| **YAML** | Curly braces `{}` are reserved syntax for inline mappings. Embedded JSON schema examples silently corrupt if indentation is wrong. Requires an extra `pyyaml` dependency. |
| **`.py`** | ✅ Triple-quoted strings handle multi-line text natively. Curly braces have no special meaning. `#` comments are supported. No extra dependencies. Full IDE syntax highlighting. |

To add or modify a prompt, edit `prompts.py` only — no changes to pipeline logic needed.

## Troubleshooting

### AWS Connection Fails
```bash
# Check identity
aws sts get-caller-identity

# Reconfigure
aws configure
```

### Permission Denied
Ensure IAM role/user has `bedrock:InvokeModel` permission.  
See `../BEDROCK_PERMISSION_REQUEST.md`.

### JSON Generation Fails
- Check image resolution (≥350×1000px)
- Verify image is actually a flowchart/diagram
- Check AWS Bedrock service status
- Try increasing `MAX_TOKENS` in config

## Output Format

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
        "description": "Brief description"
      }
    ],
    "edges": [
      {
        "from": "N1",
        "to": "N2",
        "relation": "depends_on"
      }
    ]
  },
  "validation_summary": {
    "layers_identified": ["FOUNDATION", "CORE"],
    "total_nodes": 2,
    "total_edges": 1
  }
}
```

## Performance

- **Speed**: 5-30 seconds per flowchart
- **Success rate**: >95% for clear diagrams
- **Model**: Claude 3.5 Sonnet
- **Cost**: ~$0.003 per image (1024×1024)

---

**Version**: 3.0  
**Last Updated**: 2026-02-02
