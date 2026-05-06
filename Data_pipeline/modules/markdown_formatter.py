#!/usr/bin/env python3
"""
Markdown Formatter Module
Handles conversion of extracted data to Markdown format.

Functions:
- format_table_to_markdown: Convert table data to Markdown table
- format_table_with_markitdown: Post-process table using MarkItDown
- format_image_section: Format image with OCR text and diagram data
- format_page_header: Create page header in Markdown
- clean_cell_content: Clean table cell content
"""

from typing import List, Dict, Optional
import re
from io import StringIO

# Try to import MarkItDown for advanced table processing
try:
    from markitdown import MarkItDown
    MARKITDOWN_AVAILABLE = True
except ImportError:
    MARKITDOWN_AVAILABLE = False
    print("Warning: MarkItDown not available. Install with: pip install markitdown")

# Try to import configuration
try:
    import table_config as cfg
except ImportError:
    class cfg:
        REPLACE_NEWLINES_WITH = " "
        COLLAPSE_SPACES = True
        ESCAPE_PIPE_CHARS = True
        TABLE_COLUMN_HEADERS = ['Property', 'Test Condition', 'Unit', 'Standard', 'Value']


class MarkdownFormatter:
    """Formats extracted data as Markdown"""
    
    def __init__(self, use_markitdown: bool = True):
        """Initialize markdown formatter
        
        Args:
            use_markitdown: Whether to use MarkItDown for table post-processing
        """
        self.config = cfg
        self.use_markitdown = use_markitdown and MARKITDOWN_AVAILABLE
        self.markitdown = MarkItDown() if self.use_markitdown else None
        self.mermaid_generator = None  # Lazy initialization
    
    def _init_mermaid_generator(self):
        """Initialize Mermaid generator (lazy loading)"""
        if self.mermaid_generator is None:
            try:
                import sys
                from pathlib import Path
                import importlib.util
                
                # Add bedrock_json_generator to path
                mermaid_path = Path(__file__).parent.parent / "bedrock_json_generator"
                if str(mermaid_path) not in sys.path:
                    sys.path.insert(0, str(mermaid_path))
                
                # Import using importlib for better compatibility
                spec = importlib.util.spec_from_file_location(
                    "api_mermaid_generator",
                    mermaid_path / "api_mermaid_generator.py"
                )
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                
                self.mermaid_generator = module.BedrockMermaidGenerator()
            except Exception as e:
                # Silently fallback to standard flowchart format
                self.mermaid_generator = False
        return self.mermaid_generator
    
    def _generate_mermaid_code(self, image_path: str) -> Optional[str]:
        """
        Generate Mermaid code from flowchart image using AWS Bedrock.
        
        Args:
            image_path: Path to flowchart image
            
        Returns:
            Mermaid code string or None if generation fails
        """
        generator = self._init_mermaid_generator()
        if not generator or generator is False:
            return None
        
        try:
            # Generate Mermaid code using Bedrock
            result = generator.analyze_image(image_path)
            if result:
                # Extract clean mermaid code
                mermaid_code = generator.extract_mermaid_code(result)
                return mermaid_code
        except Exception:
            # Silently fallback (e.g., no Bedrock API access)
            pass
        
        return None
    
    def format_table_to_markdown(self, table_data: List[List[str]], add_standard_headers: bool = False, 
                                 use_markitdown_postprocess: bool = None, preserve_layout: bool = False) -> str:
        """
        Convert table data to Markdown table format.
        
        Args:
            table_data: 2D list of table cells
            add_standard_headers: Whether to add standard column headers if missing
            use_markitdown_postprocess: Whether to use MarkItDown for post-processing (None = use default)
            preserve_layout: If True, format as code block with preserved spacing (for borderless tables)
            
        Returns:
            Markdown table string
        """
        if not table_data or len(table_data) == 0:
            return ""
        
        # If preserve_layout is True, format as plain text with spacing
        if preserve_layout:
            return self.format_borderless_table_as_text(table_data)
        
        # Determine if we should use MarkItDown post-processing
        use_md_postprocess = use_markitdown_postprocess if use_markitdown_postprocess is not None else self.use_markitdown
        
        # First, fill merged cells (None or empty values)
        table_data = self._fill_merged_cells(table_data)
        
        # Clean table data
        cleaned_table = []
        for row in table_data:
            cleaned_row = [self.clean_cell_content(str(cell)) for cell in row]
            cleaned_table.append(cleaned_row)
        
        # Add standard headers if requested and first row is not header-like
        if add_standard_headers and len(cleaned_table) > 0:
            first_row = cleaned_table[0]
            # Check if first row looks like headers (short text, no numbers)
            is_header = all(len(cell) < 30 and not any(c.isdigit() for c in cell) 
                          for cell in first_row if cell)
            
            if not is_header:
                # Prepend standard headers
                num_cols = len(first_row)
                headers = self.config.TABLE_COLUMN_HEADERS[:num_cols]
                # Pad with empty headers if needed
                while len(headers) < num_cols:
                    headers.append(f"Column {len(headers) + 1}")
                cleaned_table.insert(0, headers)
        
        # Build basic Markdown table
        md_table = self._build_markdown_table(cleaned_table)
        
        # Post-process with MarkItDown if available and enabled
        if use_md_postprocess and self.markitdown:
            try:
                md_table = self._postprocess_with_markitdown(md_table, cleaned_table)
            except Exception as e:
                print(f"  Note: MarkItDown post-processing failed, using basic format: {e}")
        
        return md_table
    
    def format_borderless_table_as_text(self, table_data: List[List[str]]) -> str:
        """
        Format borderless table as plain text with preserved column alignment.
        No table borders - uses monospace formatting and whitespace for layout.
        
        Args:
            table_data: 2D list of table cells
            
        Returns:
            Formatted text in code block with preserved layout
        """
        if not table_data:
            return ""
        
        # Calculate maximum width for each column
        num_cols = max(len(row) for row in table_data)
        col_widths = [0] * num_cols
        
        # Clean and measure all cells
        cleaned_data = []
        for row in table_data:
            cleaned_row = []
            for i, cell in enumerate(row):
                cell_text = str(cell).strip() if cell else ""
                cleaned_row.append(cell_text)
                if i < num_cols:
                    col_widths[i] = max(col_widths[i], len(cell_text))
            cleaned_data.append(cleaned_row)
        
        # Add minimum column width
        col_widths = [max(w, 10) for w in col_widths]
        
        # Build formatted lines
        lines = []
        for row in cleaned_data:
            row_texts = []
            for i in range(num_cols):
                cell_text = row[i] if i < len(row) else ""
                # Pad to column width
                padded = cell_text.ljust(col_widths[i])
                row_texts.append(padded)
            
            line = "  ".join(row_texts)  # 2 spaces between columns
            lines.append(line)
        
        # Wrap in code block for monospace rendering
        result = "```\n" + "\n".join(lines) + "\n```"
        return result
    
    def _build_markdown_table(self, table_data: List[List[str]]) -> str:
        """Build basic Markdown table from cleaned data."""
        md_lines = []
        
        if len(table_data) > 0:
            num_cols = len(table_data[0])
            
            # All rows (including first row as data)
            for row in table_data:
                # Pad row if shorter than needed
                while len(row) < num_cols:
                    row.append("")
                row_str = "| " + " | ".join(row[:num_cols]) + " |"
                md_lines.append(row_str)
        
        return "\n".join(md_lines)
    
    def clean_cell_content(self, cell: str) -> str:
        """
        Clean table cell content for Markdown.
        
        - Preserve structured content with labels (Name:, Address:, etc.)
        - Replace other newlines with <br> for Markdown line breaks
        - Collapse multiple spaces
        - Escape pipe characters
        - Strip leading/trailing whitespace
        
        Args:
            cell: Raw cell content
            
        Returns:
            Cleaned cell content
        """
        if not cell:
            return ""
        
        cell = str(cell)
        
        # Check if cell contains structured fields (like Name:, Address:, Certificate:)
        structured_indicators = ['Name:', 'Address:', 'Certificate', 'Number:', 'Contract', 'Date:', 'Place:']
        has_structure = any(indicator in cell for indicator in structured_indicators)
        
        # If it's structured content, preserve line breaks with <br>
        if has_structure and '\n' in cell:
            # Replace newlines with <br> for better readability in tables
            cell = cell.replace('\r\n', '<br>')
            cell = cell.replace('\n', '<br>')
            # Clean up multiple <br> tags
            import re
            cell = re.sub(r'(<br>\s*){3,}', '<br><br>', cell)
        else:
            # For non-structured content, replace newlines with spaces
            if self.config.REPLACE_NEWLINES_WITH:
                cell = cell.replace('\n', self.config.REPLACE_NEWLINES_WITH)
                cell = cell.replace('\r', self.config.REPLACE_NEWLINES_WITH)
        
        # Collapse spaces (but not if we just added <br> tags)
        if self.config.COLLAPSE_SPACES and '<br>' not in cell:
            import re
            cell = re.sub(r'\s+', ' ', cell)
        
        # Escape pipe characters (for Markdown)
        if self.config.ESCAPE_PIPE_CHARS:
            cell = cell.replace('|', '\\|')
        
        return cell.strip()
    
    def _fill_merged_cells(self, table_data: List[List[str]]) -> List[List[str]]:
        """
        Fill merged cells (None or empty) with appropriate values.
        
        Strategy:
        1. Vertical merges: propagate last non-empty value downward within column
        2. Horizontal merges: keep empty (they'll be handled in markdown)
        
        Args:
            table_data: Raw table data with possible None/empty merged cells
            
        Returns:
            Table data with filled merged cells
        """
        if not table_data:
            return table_data
        
        # Make a copy to avoid modifying original
        filled = [row[:] for row in table_data]
        
        # Get dimensions
        num_rows = len(filled)
        num_cols = max(len(row) for row in filled) if filled else 0
        
        # Normalize row lengths
        for row in filled:
            while len(row) < num_cols:
                row.append(None)
        
        # Fill vertical merges (column by column)
        for col_idx in range(num_cols):
            last_value = None
            for row_idx in range(num_rows):
                cell = filled[row_idx][col_idx]
                
                # Check if cell is empty/None (merged cell indicator)
                if cell is None or (isinstance(cell, str) and cell.strip() == ''):
                    # Use last value if available
                    if last_value is not None:
                        filled[row_idx][col_idx] = last_value
                    else:
                        filled[row_idx][col_idx] = ''  # Keep empty if no previous value
                else:
                    # Update last value
                    last_value = cell
        
        return filled
    
    def _postprocess_with_markitdown(self, md_table: str, table_data: List[List[str]]) -> str:
        """
        Post-process markdown table using MarkItDown for improved formatting.
        
        Strategy:
        1. Convert markdown table to HTML
        2. Use MarkItDown to process HTML (it has better table handling)
        3. Extract and return cleaned markdown
        
        Args:
            md_table: Initial markdown table string
            table_data: Original table data for fallback
            
        Returns:
            Post-processed markdown table
        """
        # Convert markdown table to HTML for MarkItDown processing
        html_table = self._markdown_table_to_html(table_data)
        
        # Create temporary HTML document
        html_doc = f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body>
{html_table}
</body>
</html>"""
        
        # Use MarkItDown to process (it will normalize and clean)
        # Note: MarkItDown works with files, so we'll use a different approach
        # Instead, we'll apply MarkItDown-inspired improvements directly
        
        return self._apply_table_improvements(md_table, table_data)
    
    def _markdown_table_to_html(self, table_data: List[List[str]]) -> str:
        """Convert table data to HTML table."""
        if not table_data:
            return ""
        
        html_parts = ['<table>']
        
        # Header
        if len(table_data) > 0:
            html_parts.append('  <thead>')
            html_parts.append('    <tr>')
            for cell in table_data[0]:
                html_parts.append(f'      <th>{self._html_escape(cell)}</th>')
            html_parts.append('    </tr>')
            html_parts.append('  </thead>')
        
        # Body
        if len(table_data) > 1:
            html_parts.append('  <tbody>')
            for row in table_data[1:]:
                html_parts.append('    <tr>')
                for cell in row:
                    html_parts.append(f'      <td>{self._html_escape(cell)}</td>')
                html_parts.append('    </tr>')
            html_parts.append('  </tbody>')
        
        html_parts.append('</table>')
        return '\n'.join(html_parts)
    
    def _html_escape(self, text: str) -> str:
        """Escape HTML special characters."""
        text = str(text)
        text = text.replace('&', '&amp;')
        text = text.replace('<', '&lt;')
        text = text.replace('>', '&gt;')
        text = text.replace('"', '&quot;')
        text = text.replace("'", '&#39;')
        return text
    
    def _apply_table_improvements(self, md_table: str, table_data: List[List[str]]) -> str:
        """
        Apply MarkItDown-inspired improvements to markdown table.
        
        Improvements:
        1. Normalize column widths for better readability
        2. Fix alignment issues
        3. Remove duplicate consecutive values (merged cell artifacts)
        4. Ensure consistent spacing
        
        Args:
            md_table: Original markdown table
            table_data: Original table data
            
        Returns:
            Improved markdown table
        """
        lines = md_table.split('\n')
        if len(lines) < 2:
            return md_table
        
        # Parse table structure
        rows = []
        for line in lines:
            if line.strip().startswith('|'):
                # Extract cells
                cells = [cell.strip() for cell in line.split('|')[1:-1]]
                rows.append(cells)
        
        if len(rows) < 2:
            return md_table
        
        # Calculate optimal column widths
        num_cols = len(rows[0])
        col_widths = [0] * num_cols
        
        for row in rows:
            # Check if it's a separator row (contains only dashes and pipes)
            is_separator = all(cell.replace('-', '').replace(' ', '') == '' for cell in row if cell)
            if not is_separator:  # Skip separator row
                for i, cell in enumerate(row[:num_cols]):
                    col_widths[i] = max(col_widths[i], len(cell))
        
        # Rebuild table with consistent widths (no separator row)
        improved_lines = []
        for i, row in enumerate(rows):
            # Check if this is a separator row
            is_separator = all(cell.replace('-', '').replace(' ', '') == '' for cell in row if cell)
            if not is_separator:  # Skip separator rows
                padded_cells = [cell.ljust(col_widths[j]) for j, cell in enumerate(row[:num_cols])]
                improved_lines.append('| ' + ' | '.join(padded_cells) + ' |')
        
        return '\n'.join(improved_lines)
    
    def format_image_section(self, image_data: Dict, page_num: int, img_index: int) -> str:
        """
        Format image section with OCR text and diagram data.
        Generates Mermaid flowchart code for diagrams using AWS Bedrock.
        
        Args:
            image_data: Dict with filename, path, ocr_text, diagram_data
            page_num: Page number (1-indexed for display)
            img_index: Image index (1-indexed for display)
            
        Returns:
            Markdown formatted image section
        """
        lines = []
        
        # Check if this is a flowchart/diagram (has nodes)
        diagram_data = image_data.get('diagram_data')
        has_nodes = diagram_data and diagram_data.get('nodes') and len(diagram_data['nodes']) > 0
        
        if has_nodes:
            # Try to generate Mermaid code for flowcharts
            mermaid_code = self._generate_mermaid_code(image_data['path'])
            
            if mermaid_code:
                # Format as Figure with Mermaid code block
                lines.append(f"### Figure {img_index}: Flowchart (Page {page_num})")
                lines.append("")
                lines.append("```mermaid")
                lines.append(mermaid_code)
                lines.append("```")
                lines.append("")
                
                # Add image reference as fallback
                lines.append(f"<details><summary>Original Image</summary>")
                lines.append("")
                lines.append(f"![{image_data['filename']}]({image_data['path']})")
                lines.append("")
                lines.append("</details>")
                lines.append("")
                return '\n'.join(lines)
        
        # Standard image format (non-flowchart)
        lines.append(f"#### Image {img_index} (Page {page_num})")
        lines.append("")
        
        # Image reference
        lines.append(f"![{image_data['filename']}]({image_data['path']})")
        lines.append("")
        
        # OCR text if available
        if image_data.get('ocr_text'):
            lines.append("**Extracted Text:**")
            lines.append("")
            
            # Format OCR text as table if it has structure
            ocr_text = image_data['ocr_text']
            if isinstance(ocr_text, str):
                ocr_text = ocr_text.strip()
                if len(ocr_text) > 0:
                    # Simple table format without separator
                    lines.append("| Detected Text |")
                    lines.append(f"| {ocr_text} |")
                    lines.append("")
        
        # Diagram data if available
        diagram = image_data.get('diagram_data')
        if diagram and diagram.get('nodes'):
            lines.append("**Flowchart Analysis:**")
            lines.append("")
            
            # Summary statistics
            lines.append(f"- **Components:** {diagram.get('text_count', 0)}")
            lines.append(f"- **Arrows:** {diagram.get('arrow_count', 0)}")
            lines.append(f"- **Connections:** {diagram.get('connection_count', 0)}")
            lines.append("")
            
            # Semantic summary if available (LLM-enhanced or rule-based)
            if diagram.get('semantic_summary'):
                lines.append("**Semantic Description:**")
                lines.append("")
                summary = diagram['semantic_summary']
                # Handle both dict (with 'final' key) and string formats
                if isinstance(summary, dict):
                    final_summary = summary.get('final', summary.get('rule_based', ''))
                    if final_summary:
                        lines.append(final_summary)
                elif isinstance(summary, str):
                    lines.append(summary)
                lines.append("")
            
            # Node list
            if diagram.get('nodes'):
                lines.append("**Detected Components:**")
                lines.append("")
                for i, node in enumerate(diagram['nodes'][:10], 1):  # Limit to 10
                    if isinstance(node, dict):
                        text = str(node.get('text', ''))
                    else:
                        text = str(node)
                    lines.append(f"{i}. {text}")
                if len(diagram['nodes']) > 10:
                    lines.append(f"... and {len(diagram['nodes']) - 10} more")
                lines.append("")
            
            # Connection list
            if diagram.get('connections'):
                lines.append("**Flow Connections:**")
                lines.append("")
                for conn in diagram['connections'][:8]:  # Limit to 8
                    if isinstance(conn, dict):
                        from_text = str(conn.get('from', ''))
                        to_text = str(conn.get('to', ''))
                        lines.append(f"- {from_text} → {to_text}")
                    else:
                        lines.append(f"- {str(conn)}")
                if len(diagram['connections']) > 8:
                    lines.append(f"... and {len(diagram['connections']) - 8} more")
                lines.append("")
        
        return "\n".join(lines)
    
    def format_page_header(self, page_num: int) -> str:
        """
        Create page header in Markdown.
        
        Args:
            page_num: Page number (1-indexed)
            
        Returns:
            Markdown page header
        """
        return f"## Page {page_num}\n"
    
    def format_document_header(self, title: str, metadata: Optional[Dict] = None) -> str:
        """
        Create document header with metadata.
        
        Args:
            title: Document title
            metadata: Optional metadata dict
            
        Returns:
            Markdown document header
        """
        lines = [f"# {title}", ""]
        
        if metadata:
            lines.append("## Document Information")
            lines.append("")
            
            if metadata.get('page_count'):
                lines.append(f"- **Pages:** {metadata['page_count']}")
            
            if metadata.get('creation_date'):
                lines.append(f"- **Created:** {metadata['creation_date']}")
            
            if metadata.get('author'):
                lines.append(f"- **Author:** {metadata['author']}")
            
            lines.append("")
            lines.append("---")
            lines.append("")
        
        return "\n".join(lines)
    
    def format_section_separator(self) -> str:
        """Create section separator"""
        return "\n---\n\n"
    
    def format_list(self, items: List[str], ordered: bool = False) -> str:
        """
        Format list in Markdown.
        
        Args:
            items: List items
            ordered: Whether to use ordered list (1. 2. 3.) or unordered (-)
            
        Returns:
            Markdown list
        """
        lines = []
        for i, item in enumerate(items, 1):
            if ordered:
                lines.append(f"{i}. {item}")
            else:
                lines.append(f"- {item}")
        return "\n".join(lines)
