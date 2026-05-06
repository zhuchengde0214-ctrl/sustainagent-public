# Flowchart Processing Pipeline - README

## Overview

A production-ready flowchart processing pipeline that extracts flowcharts from PDFs and converts them to structured, machine-readable JSON format.

## Quick Start

### 1. AWS Configuration

The pipeline uses AWS Bedrock Claude 3.5 for flowchart analysis. Configure AWS credentials:

**Option A: Environment Variables (Recommended)**
```bash
export AWS_ACCESS_KEY_ID=your_access_key
export AWS_SECRET_ACCESS_KEY=your_secret_key
export AWS_DEFAULT_REGION=us-east-1
```

**Option B: AWS CLI**
```bash
aws configure
```

**Option C: IAM Role (EC2/Lambda)**
- No configuration needed if running on AWS with proper IAM role

### 2. Install Dependencies

```bash
pip install pymupdf pillow langchain-aws boto3
```

### 3. Run Pipeline

```bash
# Process a PDF with flowcharts
python modules/flowchart_pipeline.py data_input/your_document.pdf

# Output will be in: data_output/your_document/flowcharts/
```

## Pipeline Architecture

```
PDF → Extract → Prepare → LLM Compile → Validate → Package → Persist
```

**6 Stages:**
1. **Extract** - Extract flowchart images from PDF
2. **Prepare** - Organize input data (image path, page, bbox)
3. **LLM Compile** - Generate Graph JSON + Mermaid code
4. **Validate** - Schema + graph rules validation
5. **Package** - Create structured markdown
6. **Persist** - Save to disk with metadata

## Output Structure

```
data_output/
  document_name/
    flowcharts/
      page1_img1_flowchart.md    # Complete markdown
      page1_img1_graph.json       # Graph JSON (RAG-friendly)
      flowcharts_metadata.json    # Summary
    images/
      page1_img1.png              # Original image
```

## Graph JSON Schemas

### Production Schema (Strict Hierarchy)

For production systems requiring strict validation:

```json
{
  "schema_version": "1.0",
  "graph": {
    "direction": "TD",
    "nodes": [
      {"id": "N1", "kind": "root", "text": "Process Name"},
      {"id": "N2", "kind": "method", "text": "Method Name"},
      {"id": "N3", "kind": "output", "text": "Output Name"},
      {"id": "N4", "kind": "input", "text": "Input Data (index=1)"}
    ],
    "edges": [
      {"from": "N1", "to": "N2", "relation": "selects"},
      {"from": "N2", "to": "N3", "relation": "contains"},
      {"from": "N3", "to": "N4", "relation": "contains"}
    ],
    "ambiguities": []
  },
  "lookup": {
    "Output Name": {"Input Data": 1}
  },
  "notes": []
}
```

**Hierarchy Rules:**
- `root` → `method` (optional) → `output` → `input`
- Relations: `selects` (root→method), `contains` (method→output, output→input)
- Exactly one root node required
- No orphan nodes allowed

### Legacy Schema (General Purpose)

For general use with flexible node types:

```json
{
  "nodes": [
    {"id": "node1", "label": "Start", "type": "start"},
    {"id": "node2", "label": "Process", "type": "process"}
  ],
  "edges": [
    {"from": "node1", "to": "node2", "label": ""}
  ],
  "metadata": {
    "direction": "TD",
    "confidence": "high"
  }
}
```

## Usage Examples

### Python API

```python
from modules.flowchart_pipeline import FlowchartPipeline

# Initialize pipeline
pipeline = FlowchartPipeline(output_base_dir="data_output")

# Process PDF
summary = pipeline.process_pdf("data_input/document.pdf")

# Access results
for fc in summary['flowcharts']:
    print(f"Page {fc['page']}: {fc['files']['markdown']}")
    # Graph JSON available at: fc['files']['json']
```

### Validation Only

```python
from modules.flowchart_validator import FlowchartValidator

validator = FlowchartValidator()

# Validate graph JSON
is_valid, errors, warnings = validator.validate(graph_json)

if is_valid:
    print("✅ Valid")
else:
    print(f"❌ Errors: {errors}")
```

## Configuration

### Bedrock Settings

Edit `bedrock_json_generator/bedrock_config.py`:

```python
BEDROCK_REGION = "us-east-1"
BEDROCK_MODEL_ID = "anthropic.claude-3-5-sonnet-20240620-v1:0"
TEMPERATURE = 0.3
MAX_TOKENS = 2048
```

### Image Filtering

Edit `modules/flowchart_extractor.py`:

```python
self.min_width = 700   # Minimum image width
self.min_height = 700  # Minimum image height
```

## Testing

```bash
# Test validator (no AWS required)
python test_flowchart_pipeline.py validator

# Test complete pipeline (requires AWS Bedrock)
python test_flowchart_pipeline.py

# Test production schema
python test_production_schema.py
```

All tests should pass ✅

## File Structure

```
Data/
├── modules/
│   ├── flowchart_extractor.py      # Extract images
│   ├── flowchart_validator.py      # Validate graphs
│   └── flowchart_pipeline.py       # Orchestrate pipeline
├── bedrock_json_generator/
│   ├── bedrock_api_legacy.py       # LLM integration
│   └── bedrock_config.py            # AWS config
├── test_flowchart_pipeline.py      # Tests
├── test_production_schema.py       # Schema tests
├── README.md                       # This file
├── FLOWCHART_PIPELINE.md           # Detailed docs
└── PRODUCTION_SCHEMA.md            # Schema reference
```

## Validation Rules

### Required (Errors)
- ✅ Nodes and edges must exist
- ✅ Each node must have unique ID
- ✅ Edge references must exist
- ✅ Production schema: one root, strict hierarchy

### Recommended (Warnings)
- ⚠️ No orphan nodes
- ⚠️ At least one start/root node
- ⚠️ Decision nodes ≥2 outgoing edges

## Features

- **Dual Schema Support** - Production (strict) + Legacy (flexible)
- **Automatic Validation** - 15+ rules checked
- **RAG-Ready** - Separate JSON files for easy indexing
- **Complete Metadata** - Source info, timestamps, validation results
- **Mermaid Export** - Visual diagrams alongside structured data
- **Modular Design** - Use stages independently

## Troubleshooting

### AWS Authentication Issues

```bash
# Check AWS credentials
aws sts get-caller-identity

# Test Bedrock access
aws bedrock list-foundation-models --region us-east-1
```

### Import Errors

```bash
# Ensure correct Python path (run from Data_pipeline/ directory)
python -c "from modules.flowchart_pipeline import FlowchartPipeline; print('OK')"
```

### No Flowcharts Found

- Check image size filters in `flowchart_extractor.py`
- Verify PDF contains actual flowchart images
- Images must be ≥700x700 pixels by default

## Advanced Usage

### Custom Validation Rules

```python
from modules.flowchart_validator import FlowchartValidator

class CustomValidator(FlowchartValidator):
    def _validate_graph_rules(self, graph_json):
        super()._validate_graph_rules(graph_json)
        # Add custom rules here
```

### Batch Processing

```python
from pathlib import Path
from modules.flowchart_pipeline import FlowchartPipeline

pipeline = FlowchartPipeline()
for pdf in Path("data_input").glob("*.pdf"):
    summary = pipeline.process_pdf(str(pdf))
    print(f"Processed {pdf.name}: {len(summary['flowcharts'])} flowcharts")
```

## Documentation

- **[FLOWCHART_PIPELINE.md](FLOWCHART_PIPELINE.md)** - Detailed pipeline documentation
- **[PRODUCTION_SCHEMA.md](PRODUCTION_SCHEMA.md)** - Production schema reference
- **[.env.example](.env.example)** - Configuration template

## License

See project root for license information.

---

**Status**: ✅ Production Ready  
**Last Updated**: 2026-01-30  
**Python**: 3.8+  
**AWS**: Bedrock with Claude 3.5
