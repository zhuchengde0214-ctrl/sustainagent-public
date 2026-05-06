#!/bin/bash
# Quick Start Script
# For first-time use: verify environment and process sample files

set -e  # Exit immediately on error

echo "=========================================="
echo "  SustainAgent PDF Processing System"
echo "  Quick Start Check"
echo "=========================================="
echo ""

# 1. Check Python version
echo "✓ Checking Python version..."
python3 --version || {
    echo "❌ Python 3 not found. Please install it first."
    exit 1
}
echo ""

# 2. Check dependencies
echo "✓ Checking key dependencies..."
python3 -c "
import sys
missing = []
try:
    import pymupdf
    import pdfplumber
    import PIL
    import boto3
    from langchain_aws import ChatBedrock
    print('  - pymupdf: ✓')
    print('  - pdfplumber: ✓')
    print('  - Pillow: ✓')
    print('  - boto3: ✓')
    print('  - langchain-aws: ✓')
except ImportError as e:
    missing.append(str(e))
    print(f'  ❌ Missing dependency: {e}')
    print('')
    print('  Please run: pip install -r requirements_core.txt')
    sys.exit(1)
" || exit 1
echo ""

# 3. Check custom modules
echo "✓ Checking custom modules..."
python3 -c "from modules import BedrockFlowchartGenerator; print('  - modules.BedrockFlowchartGenerator: ✓')" || {
    echo "❌ Module import failed. Please ensure you run this script from the Data/ directory."
    exit 1
}
echo ""

# 4. Check AWS configuration
echo "✓ Checking AWS configuration..."
if aws sts get-caller-identity &>/dev/null; then
    echo "  - AWS Identity: ✓"
    aws sts get-caller-identity | head -n 5
else
    echo "  ⚠️  AWS Identity verification failed"
    echo "  Tips:"
    echo "    - EC2: Ensure the IAM role has bedrock:InvokeModel permissions"
    echo "    - Local: Run 'aws configure' or set up .env files"
    echo ""
    echo "  Continue? (y/n)"
    read -r response
    if [[ ! "$response" =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi
echo ""

# 5. Check input/output directories
echo "✓ Checking directory structure..."
mkdir -p data_input data_output
echo "  - data_input/: ✓"
echo "  - data_output/: ✓"
echo ""

# 6. Prompt next steps
echo "=========================================="
echo "  ✅ Environment check complete"
echo "=========================================="
echo ""
echo "Next steps:"
echo ""
echo "1. Place PDF files in data_input/ directory"
echo "   cp /path/to/your.pdf data_input/"
echo ""
echo "2. Run the processing script"
echo "   python3 run_pipeline.py data_input/your.pdf"
echo ""
echo "3. View the output"
echo "   cat data_output/your/your.md"
echo ""
echo "=========================================="
echo "Complete documentation: README.md"
echo "=========================================="
