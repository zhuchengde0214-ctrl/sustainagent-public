# SustainAgent PDF Processing

🚀 **AI-powered PDF processing**: Extract tables, text, and flowcharts using AWS Bedrock Claude 3.5 Sonnet.

## ✨ Key Features
- 📊 **Smart table extraction** - Handles bordered & borderless tables across pages
- 🔗 **Flowchart analysis** - Converts diagrams to structured JSON via AI
- 📝 **Clean text processing** - Preserves layout and structure  
- 🛡️ **Schema validation** - Deterministic output for RAG pipelines
- ☁️ **AWS Bedrock powered** - Low-temperature (0.0) calls minimize hallucination

## 🎯 Perfect For
- RAG pipeline preprocessing
- Document understanding workflows  
- Structured data extraction from technical PDFs

## 🏗️ Architecture

```
📄 PDF → 🔍 Extract → 🧠 AI Analysis → ✅ Validate → 📝 Format → 💾 Output
```

### Core Components
| Component | Purpose | 
|-----------|---------|
| **run_pipeline.py** | 🎯 Main entry point |
| **batch_process.sh** | 📦 Batch processing |
| **modules/flowchart_pipeline.py** | 🔗 Complete workflow |
| **modules/bedrock_generator.py** | ☁️ AWS Bedrock integration |
| **modules/table_processor.py** | 📊 Table extraction |
| **modules/flowchart_validator.py** | ✅ JSON validation |

## 🚀 Quick Start

### Prerequisites
- **Python 3.12+** 
- **AWS Bedrock access** (Claude 3.5 Sonnet enabled)
- **AWS credentials** configured ([AWS_AUTH_GUIDE.md](AWS_AUTH_GUIDE.md))

### Install & Run
```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Verify setup
./quickstart.sh

# 3. Process single PDF
python3 run_pipeline.py data_input/your.pdf

# 4. Batch process all PDFs
./batch_process.sh
```

### Output
```
data_output/your_document/
├── your_document.md           # Complete markdown with embedded JSON
├── flowcharts/               # Extracted flowchart images  
├── flowcharts_metadata.json  # Processing metadata
└── images/                   # All extracted images
```

## 🧪 Testing & Configuration

```bash
# Test all modules
python3 test_modules.py

# Test flowchart pipeline  
python3 test_flowchart_pipeline.py

# Verify AWS connection
./check_aws_identity.sh
```

**Configuration Files:**
- 🔑 **AWS**: [AWS_AUTH_GUIDE.md](AWS_AUTH_GUIDE.md)
- ☁️ **Bedrock**: `bedrock_json_generator/bedrock_config.py`  
- 📊 **Tables**: `table_config.py`

## 🔧 Python API

```python
# Simple usage
from modules.flowchart_pipeline import FlowchartPipeline

pipeline = FlowchartPipeline()
summary = pipeline.process_pdf("document.pdf")
```

---
**Model**: Claude 3.5 Sonnet | **Temperature**: 0.0 | **Region**: us-east-1
