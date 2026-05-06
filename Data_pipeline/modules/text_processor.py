#!/usr/bin/env python3
"""
Text Processor Module
Handles text extraction, cleaning, and section detection.

Functions:
- clean_text_paragraphs: Clean and format text paragraphs
- is_section_header: Detect section headers
- extract_product_metadata: Extract metadata from PDF
"""

import re
from typing import List, Dict
import pymupdf

# Try to import configuration
try:
    import table_config as cfg
except ImportError:
    class cfg:
        SECTION_KEYWORDS = ['properties', 'property', 'conditions', 'behavior']
        MIN_SECTION_LENGTH = 5
        MAX_NUMERIC_INDICATORS = 2
        NUMERIC_INDICATORS = ['°C', 'MPa', 'mm', 'ISO', 'bar', 'kJ', 'kg', 'N/', '%', '=']


class TextProcessor:
    """Processes text from PDF pages"""
    
    def __init__(self):
        """Initialize text processor"""
        self.config = cfg
    
    def clean_text_paragraphs(self, text: str) -> str:
        """
        Clean text by joining broken sentences and formatting paragraphs.
        Handles PDF line breaks within sentences while preserving structure.
        
        Args:
            text: Raw text from PDF
            
        Returns:
            Cleaned text with proper formatting
        """
        if not text or not text.strip():
            return text
        
        lines = text.split('\n')
        cleaned_lines = []
        current_paragraph = []
        
        # Headers/titles are typically short and may be all caps or title case
        def is_likely_header(line):
            line = line.strip()
            if not line:
                return False
            # Very short lines might be headers
            if len(line) < 60 and (line.isupper() or line.istitle()):
                return True
            # Lines ending with specific patterns
            if any(line.endswith(p) for p in ['Disclaimer', 'General', 'Conditions', 'Grade']):
                return True
            return False
        
        for i, line in enumerate(lines):
            line = line.strip()
            
            # Skip empty lines - they mark paragraph breaks
            if not line:
                if current_paragraph:
                    para_text = ' '.join(current_paragraph)
                    cleaned_lines.append(para_text)
                    current_paragraph = []
                continue
            
            # Check if this looks like a header/section title
            if is_likely_header(line):
                # Flush current paragraph first
                if current_paragraph:
                    para_text = ' '.join(current_paragraph)
                    cleaned_lines.append(para_text)
                    current_paragraph = []
                # Add header with blank line before it
                if cleaned_lines and cleaned_lines[-1]:
                    cleaned_lines.append('')
                cleaned_lines.append(line)
                cleaned_lines.append('')
                continue
            
            # Check if previous line ended with sentence-ending punctuation
            if current_paragraph:
                last_line = current_paragraph[-1]
                # If last line ends with period, exclamation, or question mark
                # AND current line starts with capital or number, start new paragraph
                if (last_line.endswith(('.', '!', '?', ':', ')')) and 
                    (line[0].isupper() or line[0].isdigit())):
                    # Complete current paragraph
                    para_text = ' '.join(current_paragraph)
                    cleaned_lines.append(para_text)
                    cleaned_lines.append('')
                    current_paragraph = [line]
                    continue
            
            # Add line to current paragraph
            current_paragraph.append(line)
        
        # Don't forget the last paragraph
        if current_paragraph:
            para_text = ' '.join(current_paragraph)
            cleaned_lines.append(para_text)
        
        # Join with newlines and clean up multiple blank lines
        result = '\n'.join(cleaned_lines)
        
        # Reduce multiple blank lines to maximum two
        while '\n\n\n' in result:
            result = result.replace('\n\n\n', '\n\n')
        
        return result
    
    def is_section_header(self, line: str) -> bool:  
        """
        Detect if a line is a section header.
        
        Criteria:
        - Contains section keywords (properties, conditions, etc.)
        - Short length (5-50 chars)
        - Few or no numeric indicators
        - Ends with colon or is title case
        
        Args:
            line: Text line to check
            
        Returns:
            True if likely a section header
        """
        if not line or len(line) < self.config.MIN_SECTION_LENGTH or len(line) > 50:
            return False
        
        line_lower = line.lower()
        
        # Check for section keywords
        has_keyword = any(keyword in line_lower for keyword in self.config.SECTION_KEYWORDS)
        
        # Check for numeric indicators (headers should have few)
        numeric_count = sum(1 for indicator in self.config.NUMERIC_INDICATORS if indicator in line)
        
        # Check if ends with colon
        ends_with_colon = line.strip().endswith(':')
        
        # Check if title case (most words start with capital)
        words = line.split()
        if len(words) > 1:
            capital_words = sum(1 for word in words if word and word[0].isupper())
            is_title_case = capital_words / len(words) > 0.6
        else:
            is_title_case = False
        
        # Decision logic
        if has_keyword and numeric_count <= self.config.MAX_NUMERIC_INDICATORS:
            return True
        
        if ends_with_colon and numeric_count == 0:
            return True
        
        if is_title_case and len(line) < 40 and numeric_count == 0:
            return True
        
        return False
    
    def extract_product_metadata(self, pdf_path: str) -> Dict[str, str]:
        """
        Extract product metadata from PDF.
        
        Looks for:
        - Product name/code
        - Document title
        - Creation date
        - Page count
        
        Args:
            pdf_path: Path to PDF file
            
        Returns:
            Dict with metadata fields
        """
        metadata = {
            'title': '',
            'author': '',
            'subject': '',
            'creator': '',
            'producer': '',
            'creation_date': '',
            'modification_date': '',
            'page_count': 0
        }
        
        try:
            doc = pymupdf.open(pdf_path)
            
            # Extract PDF metadata
            pdf_metadata = doc.metadata
            if pdf_metadata:
                metadata['title'] = pdf_metadata.get('title', '')
                metadata['author'] = pdf_metadata.get('author', '')
                metadata['subject'] = pdf_metadata.get('subject', '')
                metadata['creator'] = pdf_metadata.get('creator', '')
                metadata['producer'] = pdf_metadata.get('producer', '')
                metadata['creation_date'] = pdf_metadata.get('creationDate', '')
                metadata['modification_date'] = pdf_metadata.get('modDate', '')
            
            metadata['page_count'] = len(doc)
            
            # Try to extract product name from first page
            if len(doc) > 0:
                first_page = doc[0]
                text = first_page.get_text()
                
                # Look for common product name patterns
                lines = text.split('\n')[:10]  # Check first 10 lines
                
                for line in lines:
                    line = line.strip()
                    # Pattern 1: Product code (letters + numbers)
                    if re.match(r'^[A-Z0-9]{5,20}$', line):
                        if not metadata['title']:
                            metadata['title'] = line
                        break
                    
                    # Pattern 2: Line with ® or ™ (registered product)
                    if '®' in line or '™' in line:
                        if not metadata['title']:
                            metadata['title'] = line
                        break
            
            doc.close()
            
        except Exception as e:
            print(f"Warning: Failed to extract metadata: {e}")
        
        return metadata
    
    def split_into_paragraphs(self, text: str, max_length: int = 500) -> List[str]:
        """
        Split long text into paragraphs for better readability.
        
        Args:
            text: Input text
            max_length: Maximum paragraph length
            
        Returns:
            List of paragraph strings
        """
        if not text:
            return []
        
        # Split by double newlines first
        paragraphs = re.split(r'\n\n+', text)
        
        result = []
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            
            # If paragraph is short enough, add it
            if len(para) <= max_length:
                result.append(para)
            else:
                # Split long paragraphs by sentences
                sentences = re.split(r'(?<=[.!?])\s+', para)
                current_chunk = ""
                
                for sentence in sentences:
                    if len(current_chunk) + len(sentence) <= max_length:
                        current_chunk += sentence + " "
                    else:
                        if current_chunk:
                            result.append(current_chunk.strip())
                        current_chunk = sentence + " "
                
                if current_chunk:
                    result.append(current_chunk.strip())
        
        return result
    
    def normalize_whitespace(self, text: str) -> str:
        """
        Normalize whitespace in text.
        
        - Replace tabs with spaces
        - Collapse multiple spaces
        - Remove trailing whitespace
        
        Args:
            text: Input text
            
        Returns:
            Normalized text
        """
        if not text:
            return ""
        
        # Replace tabs with spaces
        text = text.replace('\t', ' ')
        
        # Collapse multiple spaces
        text = re.sub(r' +', ' ', text)
        
        # Remove trailing whitespace from each line
        lines = text.split('\n')
        lines = [line.rstrip() for line in lines]
        
        return '\n'.join(lines)
    
    def detect_borderless_multicolumn_layout(self, page, bbox: tuple = None) -> dict:
        """
        Detect borderless multi-column layout in a PDF page region.
        Analyzes text block positions to identify column structure without borders.
        
        Args:
            page: PyMuPDF page object
            bbox: Optional bounding box (x0, y0, x1, y1). If None, uses full page
            
        Returns:
            Dict with keys:
                - 'is_multicolumn': bool, whether multi-column layout detected
                - 'columns': List of column x-ranges [(x0, x1), ...]
                - 'rows': List of row data with preserved layout
                - 'type': 'borderless_table' or 'normal_text'
        """
        if bbox is None:
            bbox = page.rect  # Use full page
        
        # Get text with position information
        text_dict = page.get_text("dict", clip=bbox)
        
        # Collect all text blocks with positions
        blocks = []
        for block in text_dict.get('blocks', []):
            if block.get('type') == 0:  # Text block
                for line in block.get('lines', []):
                    for span in line.get('spans', []):
                        text = span['text'].strip()
                        if text:
                            blocks.append({
                                'text': text,
                                'x0': span['bbox'][0],
                                'x1': span['bbox'][2],
                                'y0': span['bbox'][1],
                                'y1': span['bbox'][3],
                                'size': span.get('size', 10)
                            })
        
        if len(blocks) < 10:  # Too few blocks to analyze
            return {'is_multicolumn': False, 'type': 'normal_text'}
        
        # Analyze X positions to detect columns
        x_positions = [b['x0'] for b in blocks]
        
        # Cluster X positions to find column starts
        from collections import Counter
        x_rounded = [round(x, -1) for x in x_positions]  # Round to nearest 10
        x_freq = Counter(x_rounded)
        
        # Find potential column positions (high-frequency X positions)
        potential_columns = []
        for x, freq in x_freq.most_common():
            if freq >= 3:  # At least 3 occurrences
                potential_columns.append(x)
        
        potential_columns.sort()
        
        # Check if we have multiple columns with consistent spacing
        if len(potential_columns) < 2:
            return {'is_multicolumn': False, 'type': 'normal_text'}
        
        # Define column boundaries
        column_ranges = []
        page_width = bbox[2] - bbox[0] if isinstance(bbox, tuple) else bbox.width
        
        for i, col_x in enumerate(potential_columns):
            if i < len(potential_columns) - 1:
                next_col_x = potential_columns[i + 1]
                mid_point = (col_x + next_col_x) / 2
                column_ranges.append((col_x, mid_point))
            else:
                # Last column extends to page edge
                column_ranges.append((col_x, bbox[2] if isinstance(bbox, tuple) else bbox.x1))
        
        # Group blocks by rows (Y position)
        blocks_sorted = sorted(blocks, key=lambda b: (b['y0'], b['x0']))
        
        rows = []
        current_row = []
        current_y = None
        y_tolerance = 5  # Pixels tolerance for same row
        
        for block in blocks_sorted:
            if current_y is None:
                current_y = block['y0']
                current_row = [block]
            elif abs(block['y0'] - current_y) <= y_tolerance:
                current_row.append(block)
            else:
                if current_row:
                    rows.append(current_row)
                current_row = [block]
                current_y = block['y0']
        
        if current_row:
            rows.append(current_row)
        
        # Assign blocks to columns and build layout
        layout_rows = []
        for row_blocks in rows:
            row_data = {col_range: [] for col_range in column_ranges}
            
            for block in row_blocks:
                # Find which column this block belongs to
                block_center_x = (block['x0'] + block['x1']) / 2
                for col_range in column_ranges:
                    if col_range[0] <= block_center_x < col_range[1]:
                        row_data[col_range].append(block['text'])
                        break
            
            layout_rows.append(row_data)
        
        return {
            'is_multicolumn': True,
            'type': 'borderless_table',
            'columns': column_ranges,
            'rows': layout_rows,
            'num_columns': len(column_ranges)
        }
    
    def format_borderless_layout_as_text(self, layout_data: dict) -> str:
        """
        Format borderless multi-column layout as plain text with preserved spacing.
        No table borders added - uses whitespace to maintain column alignment.
        
        Args:
            layout_data: Output from detect_borderless_multicolumn_layout()
            
        Returns:
            Formatted text with preserved column layout
        """
        if not layout_data.get('is_multicolumn'):
            return ""
        
        lines = []
        column_ranges = layout_data['columns']
        
        # Calculate column widths for alignment
        col_widths = []
        for i, (x0, x1) in enumerate(column_ranges):
            # Estimate character width based on pixel width
            # Average character width ~7 pixels
            char_width = int((x1 - x0) / 7)
            col_widths.append(max(char_width, 20))  # Minimum 20 chars
        
        # Format each row
        for row_data in layout_data['rows']:
            row_texts = []
            
            for i, col_range in enumerate(column_ranges):
                texts = row_data.get(col_range, [])
                cell_text = ' '.join(texts) if texts else ''
                
                # Pad to column width
                if i < len(column_ranges) - 1:  # Not last column
                    cell_text = cell_text.ljust(col_widths[i])
                
                row_texts.append(cell_text)
            
            line = '  '.join(row_texts)  # 2 spaces between columns
            lines.append(line)
        
        return '\n'.join(lines)
