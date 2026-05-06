#!/usr/bin/env python3
"""
File-based unit tests - Each test class represents one source file
Run: python3 test_modules.py
"""

import unittest
import sys
from pathlib import Path
import json
from bedrock_config import TEMPERATURE, MAX_TOKENS, BEDROCK_MODEL_ID

# Test data
SAMPLE_TEXT = "Test paragraph.\n\nAnother paragraph with  multiple   spaces."
SAMPLE_GRAPH = {
    "nodes": [
        {"id": "N1", "name": "Node1", "layer_type": "FOUNDATION"},
        {"id": "N2", "name": "Node2", "layer_type": "CORE"}
    ],
    "edges": [
        {"from": "N1", "to": "N2", "relation": "depends_on"}
    ]
}


class Test_bedrock_config_py(unittest.TestCase):
    """Test: bedrock_json_generator/bedrock_config.py"""
    
    def test_config_file(self):
        """Verify config values are correct"""
        sys.path.insert(0, str(Path(__file__).parent / "bedrock_json_generator"))
        
        
        self.assertEqual(TEMPERATURE, 0.0, "Temperature should be 0.0 for deterministic output")
        self.assertGreater(MAX_TOKENS, 0, "MAX_TOKENS must be positive")
        self.assertIn("claude", BEDROCK_MODEL_ID.lower(), "Should use Claude model")
        print(f"    ✓ bedrock_config.py - OK (temp={TEMPERATURE}, max_tokens={MAX_TOKENS})")


class Test_text_processor_py(unittest.TestCase):
    """Test: modules/text_processor.py"""
    
    def test_text_processor(self):
        """Verify TextProcessor functionality"""
        from modules import TextProcessor
        processor = TextProcessor()
        
        # Test clean_text_paragraphs method
        result = processor.clean_text_paragraphs(SAMPLE_TEXT)
        self.assertIsInstance(result, str, "Should return string")
        self.assertIn("Test paragraph", result, "Should contain original text")
        
        # Test new borderless detection methods
        self.assertTrue(hasattr(processor, 'detect_borderless_multicolumn_layout'), 
                       "Should have borderless detection method")
        self.assertTrue(hasattr(processor, 'format_borderless_layout_as_text'),
                       "Should have borderless formatting method")
        
        print("    ✓ text_processor.py - OK (including borderless multi-column detection)")


class Test_table_processor_py(unittest.TestCase):
    """Test: modules/table_processor.py"""
    
    def test_table_processor(self):
        """Verify TableProcessor can be initialized"""
        from modules import TableProcessor
        processor = TableProcessor()
        
        self.assertIsNotNone(processor, "Should initialize successfully")
        self.assertTrue(hasattr(processor, 'extract_tables_from_page'), "Should have extraction method")
        print("    ✓ table_processor.py - OK")


class Test_markdown_formatter_py(unittest.TestCase):
    """Test: modules/markdown_formatter.py"""
    
    def test_markdown_formatter(self):
        """Verify MarkdownFormatter methods work"""
        from modules import MarkdownFormatter
        formatter = MarkdownFormatter()
        
        # Test format_page_header
        header = formatter.format_page_header(1)
        self.assertIn("Page 1", header, "Should format page header")
        
        # Test format_list
        items = ["Item 1", "Item 2"]
        result = formatter.format_list(items)
        self.assertIn("- Item 1", result, "Should format list items")
        
        # Test new borderless table formatting
        self.assertTrue(hasattr(formatter, 'format_borderless_table_as_text'),
                       "Should have borderless table formatting method")
        
        # Test borderless formatting with sample data
        sample_table = [
            ["Column A", "Column B", "Column C"],
            ["Data 1", "Data 2", "Data 3"],
            ["Data 4", "Data 5", "Data 6"]
        ]
        borderless_output = formatter.format_borderless_table_as_text(sample_table)
        self.assertIn("```", borderless_output, "Should wrap in code block")
        self.assertIn("Column A", borderless_output, "Should contain table data")
        
        print("    ✓ markdown_formatter.py - OK (including borderless layout formatting)")


class Test_flowchart_extractor_py(unittest.TestCase):
    """Test: modules/flowchart_extractor.py"""
    
    def test_flowchart_extractor(self):
        """Verify FlowchartExtractor can be initialized"""
        from modules import FlowchartExtractor
        extractor = FlowchartExtractor()
        
        self.assertIsNotNone(extractor, "Should initialize successfully")
        self.assertTrue(hasattr(extractor, 'extract_images'), "Should have extraction method")
        print("    ✓ flowchart_extractor.py - OK")


class Test_bedrock_generator_py(unittest.TestCase):
    """Test: modules/bedrock_generator.py"""
    
    def test_bedrock_generator(self):
        """Verify BedrockFlowchartGenerator initialization and methods"""
        from modules import BedrockFlowchartGenerator
        generator = BedrockFlowchartGenerator(temperature=0.0)
        
        # Test initialization
        self.assertEqual(generator.temperature, 0.0, "Temperature should be 0.0")
        self.assertIsNotNone(generator.client, "Client should be initialized")
        
        # Test prompt generation
        prompt = generator.get_architecture_prompt()
        self.assertIsInstance(prompt, str, "Prompt should be string")
        self.assertIn("JSON", prompt, "Prompt should mention JSON")
        print("    ✓ bedrock_generator.py - OK")


class Test_modules_init_py(unittest.TestCase):
    """Test: modules/__init__.py"""
    
    def test_module_exports(self):
        """Verify all modules are exported correctly"""
        from modules import (
            TextProcessor,
            TableProcessor,
            MarkdownFormatter,
            FlowchartExtractor,
            BedrockFlowchartGenerator,
        )

        # Verify all exports exist
        self.assertIsNotNone(TextProcessor, "TextProcessor should be exported")
        self.assertIsNotNone(TableProcessor, "TableProcessor should be exported")
        self.assertIsNotNone(MarkdownFormatter, "MarkdownFormatter should be exported")
        self.assertIsNotNone(FlowchartExtractor, "FlowchartExtractor should be exported")
        self.assertIsNotNone(BedrockFlowchartGenerator, "BedrockFlowchartGenerator should be exported")
        print("    ✓ modules/__init__.py - OK")


def run_tests():
    """Run all tests - each test class represents one source file"""
    print("\n" + "="*70)
    print("  File-Based Module Testing")
    print("  Each node represents one source file")
    print("="*70 + "\n")
    
    # Create test suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    
    # Add tests in logical order (config first, then modules)
    test_classes = [
        Test_bedrock_config_py,
        Test_text_processor_py,
        Test_table_processor_py,
        Test_markdown_formatter_py,
        Test_flowchart_extractor_py,
        Test_bedrock_generator_py,
        Test_modules_init_py,
    ]
    
    for test_class in test_classes:
        suite.addTests(loader.loadTestsFromTestCase(test_class))
    
    # Run tests with custom result tracking
    runner = unittest.TextTestRunner(verbosity=1)
    result = runner.run(suite)
    
    # Show detailed summary
    print("\n" + "="*70)
    print(f"  Test Summary")
    print("="*70)
    print(f"  Total files tested: {len(test_classes)}")
    print(f"  Passed: {len(test_classes) - len(result.failures) - len(result.errors)}")
    print(f"  Failed: {len(result.failures) + len(result.errors)}")
    
    if result.failures or result.errors:
        print("\n" + "="*70)
        print("  ❌ FAILED FILES:")
        print("="*70)
        for test, traceback in result.failures + result.errors:
            # Extract filename from test class name
            test_class_name = test.__class__.__name__
            if test_class_name.startswith("Test_") and test_class_name.endswith("_py"):
                filename = test_class_name[5:].replace("_py", ".py").replace("_", "/", 1)
                print(f"  ❌ {filename}")
                print(f"     Error: {traceback.split(chr(10))[-2] if traceback else 'Unknown error'}")
    else:
        print("\n  ✅ All files passed!")
    
    print("="*70 + "\n")
    
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
