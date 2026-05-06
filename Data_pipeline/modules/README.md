# Modules - Core Processing Components

This directory contains the core processing modules for the PDF pipeline.

## Module Overview

| Module | Purpose | Key Classes |
|--------|---------|-------------|
| `bedrock_generator.py` | AWS Bedrock API wrapper | `BedrockFlowchartGenerator` |
| `flowchart_pipeline.py` | Flowchart processing pipeline | `FlowchartPipeline` |
| `flowchart_extractor.py` | Image extraction from PDFs | `FlowchartExtractor` |
| `flowchart_validator.py` | JSON schema validation | `FlowchartValidator` |
| `table_processor.py` | Table extraction | `TableProcessor` |
| `text_processor.py` | Text cleaning | `TextProcessor` |
| `markdown_formatter.py` | Markdown generation | `MarkdownFormatter` |

## Quick API Reference

### BedrockFlowchartGenerator

Main class for generating JSON from flowchart images.

```python
from modules import BedrockFlowchartGenerator

# Initialize
generator = BedrockFlowchartGenerator(
    temperature=0.0,  # Optional, default 0.0 (no hallucination)
    max_tokens=4096   # Optional, default 4096
)

# Analyze image
result = generator.analyze_image("path/to/flowchart.png")

# Result structure
if result:
    graph = result['graph']
    nodes = graph['nodes']  # List of node dicts
    edges = graph['edges']  # List of edge dicts
    validation = result['validation_summary']
```

**Convenience function**:
```python
from modules import generate_flowchart_json

result = generate_flowchart_json("flowchart.png")
```

See `bedrock_generator_example.py` for complete usage examples.

## Configuration

Config file: `../bedrock_json_generator/bedrock_config.py`

```python
TEMPERATURE = 0.0              # 0 = completely deterministic (no hallucination)
MAX_TOKENS = 4096              # Maximum output length
DIAGRAM_TYPE = "architecture"  # "architecture" or "flowchart"
BEDROCK_MODEL_ID = "anthropic.claude-3-5-sonnet-20240620-v1:0"
```

## JSON Schema

### Architecture Mode
```json
{
  "graph": {
    "nodes": [{"id": "N1", "name": "Name", "layer_type": "FOUNDATION|CORE|..."}],
    "edges": [{"from": "N1", "to": "N2", "relation": "depends_on|..."}]
  }
}
```

### Flowchart Mode
```json
{
  "graph": {
    "nodes": [{"id": "N1", "name": "Name", "kind": "root|method|input|output"}],
    "edges": [{"from": "N1", "to": "N2", "relation": "selects|contains"}]
  }
}
```

## Troubleshooting

**Import errors**: Run from `Data/` directory  
**AWS issues**: Run `../check_aws_identity.sh`  
**JSON fails**: Check image resolution (≥350×1000px)

---

**Version**: 2.3.0
