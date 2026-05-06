#!/bin/bash
# Batch Processing Script
# Process all PDF files in data_input/ directory

set -e

INPUT_DIR="data_input"
OUTPUT_DIR="data_output"

echo "=========================================="
echo "  Batch PDF Processing"
echo "=========================================="
echo ""

# Check input directory
if [ ! -d "$INPUT_DIR" ]; then
    echo "❌ Input directory not found: $INPUT_DIR"
    exit 1
fi

# Get all PDF files
PDF_FILES=("$INPUT_DIR"/*.pdf)

# Check if PDF files exist
if [ ! -e "${PDF_FILES[0]}" ]; then
    echo "⚠️  No PDF files found in $INPUT_DIR"
    echo "Please add PDF files to $INPUT_DIR directory"
    exit 1
fi

# Count files
COUNT=${#PDF_FILES[@]}
echo "Found $COUNT PDF files"
echo ""

# Ask for confirmation
echo "Will process the following files:"
for pdf in "${PDF_FILES[@]}"; do
    echo "  - $(basename "$pdf")"
done
echo ""
echo "Continue? (y/n)"
read -r response
if [[ ! "$response" =~ ^[Yy]$ ]]; then
    echo "Cancelled"
    exit 0
fi
echo ""

# Start processing
SUCCESS=0
FAILED=0
CURRENT=0

for pdf in "${PDF_FILES[@]}"; do
    CURRENT=$((CURRENT + 1))
    PDF_NAME=$(basename "$pdf")
    
    echo "=========================================="
    echo "[$CURRENT/$COUNT] Processing: $PDF_NAME"
    echo "=========================================="
    
    if python3 run_pipeline.py "$pdf"; then
        SUCCESS=$((SUCCESS + 1))
        echo "✅ Success: $PDF_NAME"
    else
        FAILED=$((FAILED + 1))
        echo "❌ Failed: $PDF_NAME"
    fi
    echo ""
done

# Summary
echo "=========================================="
echo "  Batch Processing Complete"
echo "=========================================="
echo "Total: $COUNT files"
echo "Success: $SUCCESS"
echo "Failed: $FAILED"
echo ""
echo "Output directory: $OUTPUT_DIR/"
echo "=========================================="
