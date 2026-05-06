"""
PDF to Markdown Converter - Modular Components

This package contains the refactored modules for PDF conversion:
- table_processor.py: Table detection and extraction
- text_processor.py: Text cleaning and section detection
- markdown_formatter.py: Markdown generation and formatting
- flowchart_extractor.py: Simple flowchart image extraction
- bedrock_generator.py: AWS Bedrock API for flowchart JSON generation
"""

__version__ = "2.3.0"
__all__ = [
    'TableProcessor',
    'TextProcessor',
    'MarkdownFormatter',
    'FlowchartExtractor',
    'BedrockFlowchartGenerator',
    'generate_flowchart_json',
]

from modules.table_processor import TableProcessor
from modules.text_processor import TextProcessor
from modules.markdown_formatter import MarkdownFormatter
from modules.flowchart_extractor import FlowchartExtractor
from modules.bedrock_generator import BedrockFlowchartGenerator, generate_flowchart_json
