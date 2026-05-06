
 **SustainAgent - PDF to Structured Markdown Pipeline**

##  Project Structure
```
Data/
├── run_pipeline.py           # Main entry point — processes all PDFs
├── batch_process.sh          # Shell wrapper to batch process data_input/
├── quickstart.sh             # Environment & dependency check
├── check_aws_identity.sh     # AWS IAM / Bedrock access verification
├── requirements.txt          # Python dependencies
├── table_config.py          # Central config for table detection & formatting
├── test_modules.py           # Unit tests (7 active modules)
│
├──  modules/                  # Core processing modules
│   ├── flowchart_extractor.py  # Extracts raster flowchart images from PDF
│   ├── bedrock_generator.py    # AWS Bedrock API — image → graph JSON
│   ├── table_processor.py      # Table detection and extraction
│   ├── text_processor.py       # Text cleaning, multi-column layout detection
│   ├── markdown_formatter.py   # Assembles final Markdown output
│   └── __init__.py             # Module exports
│
├──  bedrock_json_generator/   # Bedrock config & legacy code
│   └── bedrock_config.py       # Model ID, region, temperature settings
│
├──  archive/                  # Archived unused modules
│   ├── modules/flowchart_pipeline.py
│   ├── modules/flowchart_validator.py
│   └── modules/bedrock_generator_example.py
│
├──  data_input/              # Input PDFs
└──  data_output/             # Generated Markdown + images (gitignored)
```

##  What This Does
- **Extracts tables** from PDFs (bordered and borderless)
- **Detects flowchart images** and sends them to AWS Bedrock Claude 3.5
- **Generates structured graph JSON** (nodes + edges) embedded in Markdown
- **Batch processes** all PDFs in `data_input/` in one run

##  Quick Demo
```bash
# Process all PDFs in data_input/
python3 run_pipeline.py

# Process single PDF
python3 run_pipeline.py data_input/sample.pdf

# Batch with confirmation prompt
./batch_process.sh

# Run tests
python3 test_modules.py
```

##  Status
-  All tests passing (7/7 modules)
-  AWS Bedrock integration working
-  Single unified pipeline path
-  All PDFs in data_input/ processed automatically
-  Legacy/unused modules archived

##  Technical Stack
- **Python 3.12.12** with PyMuPDF, pdfplumber, Pillow
- **AWS Bedrock** (Claude 3.5 Sonnet, temperature=0.0)
- **IAM Role** authentication (no keys needed on EC2)
- **langchain-aws** for Bedrock API calls

---
**Pipeline**: PDF → FlowchartExtractor → BedrockFlowchartGenerator → Markdown
