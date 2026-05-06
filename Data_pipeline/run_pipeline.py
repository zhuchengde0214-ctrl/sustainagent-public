#!/usr/bin/env python3
"""
Modular PDF Processing Pipeline
Text, tables, and flowchart extraction
"""
import sys
import json
from pathlib import Path
from PIL import Image
from modules import TableProcessor, TextProcessor, MarkdownFormatter, FlowchartExtractor, BedrockFlowchartGenerator
import pymupdf
import subprocess
def process_pdf(pdf_path: str):
    """
    Process a single PDF file

    Args:
        pdf_path: Path to the PDF file
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        print(f"❌ File does not exist: {pdf_path}")
        return

    print(f"📄 Processing: {pdf_path.name}\n")
    
    # Initialize processors
    table_proc = TableProcessor()
    text_proc = TextProcessor()
    md_formatter = MarkdownFormatter()
    flowchart_proc = FlowchartExtractor()
    bedrock_gen = BedrockFlowchartGenerator()  # Initialize Bedrock generator
    
    # Output directory
    output_dir = Path("data_output") / pdf_path.stem
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Open PDF
    doc = pymupdf.open(pdf_path)
    print(f"📖 Total pages: {len(doc)}\n")
    
    all_content = []
    previous_page_last_table = None  # Track cross-page tables
    
    # Process each page
    for page_num in range(len(doc)):
        page = doc[page_num]
        print(f"  Processing page {page_num + 1}/{len(doc)}...", end=" ")
        
        # Extract flowchart images
        images = flowchart_proc.extract_images(page, page_num, output_dir)
        
        # Extract tables - try bordered first, then borderless
        # Strategy 1: Detect tables with clear borders
        tables = table_proc.extract_tables_from_page(str(pdf_path), page_num, strategy="lines", pymupdf_page=page)
        
        # Strategy 2: If no bordered tables found, try borderless multi-column detection
        borderless_tables = []
        if not tables:
            layout_data = text_proc.detect_borderless_multicolumn_layout(page)
            if layout_data['is_multicolumn'] and layout_data['num_columns'] >= 2:
                # Convert borderless layout to table format
                table_data = []
                for row_data in layout_data['rows']:
                    row = []
                    for col_range in layout_data['columns']:
                        texts = row_data.get(col_range, [])
                        cell_text = ' '.join(texts) if texts else ''
                        row.append(cell_text)
                    table_data.append(row)
                
                # Add to tables list with borderless flag
                borderless_tables.append({
                    'data': table_data,
                    'bbox': (0, 0, page.rect.width, page.rect.height),
                    'strategy': 'borderless',
                    'preserve_layout': True  # Flag to use borderless formatting
                })
        
        # Combine bordered and borderless tables
        all_tables = tables + borderless_tables
        
        # Extract text (use blocks mode to preserve multi-column layout)
        raw_text = page.get_text("blocks", sort=True)
        # Convert blocks to text, preserving original layout
        text_blocks = []
        for block in raw_text:
            if block[6] == 0:  # Text block type
                text_blocks.append(block[4])  # Extract text content
        raw_text = "\n".join(text_blocks)
        text = text_proc.clean_text_paragraphs(raw_text)
        
        # Format page content: text + tables + images
        page_content = f"\n\n## Page {page_num + 1}\n\n"
        
        # Add text content
        if text.strip():
            page_content += f"{text}\n\n"
        
        # Add tables (with structure analysis)
        for i, table in enumerate(all_tables):
            # Check if this is a borderless table
            preserve_layout = table.get('preserve_layout', False)
            
            # Format table based on type
            if preserve_layout:
                # Use borderless formatting (code block with preserved spacing)
                table_md = md_formatter.format_table_to_markdown(table['data'], preserve_layout=True)
            else:
                # Use traditional markdown table formatting
                table_md = md_formatter.format_table_to_markdown(table['data'])
            
            # Detect if this is a cross-page table continuation
            is_continuation = False
            if previous_page_last_table:
                is_continuation = _is_table_continuation(previous_page_last_table['data'], table['data'])
            
            # Extract table name (from first row or text above table)
            table_name = _extract_table_name(table['data'], raw_text, page_num + 1, i)
            
            # If continuation without new name, use previous page's table name
            if is_continuation and not table_name and previous_page_last_table.get('name'):
                table_name = previous_page_last_table['name']
            
            # Analyze table structure (if method available)
            try:
                table['structure'] = table_proc.analyze_table_structure(table['data'])
                structure = table['structure']
            except AttributeError:
                # Fallback if analyze_table_structure doesn't exist
                structure = "Unknown"
            
            # Build table title
            if table_name:
                suffix = " (continued)" if is_continuation else ""
                page_content += f"### Table {i+1}: {table_name}{suffix}\n\n"
            else:
                # Even without table name, continuations should be marked
                suffix = " (continued)" if is_continuation else ""
                page_content += f"### Table {i+1}{suffix}\n\n"
            
            if structure:
                page_content += f"**Structure:** {structure}\n\n"
            page_content += f"{table_md}\n\n"
        
        # Record last table of this page (for next page detection)
        if all_tables:
            last_table = all_tables[-1]
            previous_page_last_table = {
                'data': last_table['data'],
                'name': _extract_table_name(last_table['data'], raw_text, page_num, len(all_tables)-1)
            }
        else:
            previous_page_last_table = None
        
        # Process high-resolution flowchart images with Bedrock
        highres_images = []
        for img in images:
            img_path = output_dir / img['path']
            if img_path.exists():
                try:
                    with Image.open(img_path) as im:
                        w, h = im.size
                        short, long = min(w, h), max(w, h)
                        if short >= 350 and long >= 1000:
                            highres_images.append((img, img_path))
                except Exception:
                    pass
        
        # Generate JSON for high-res flowcharts and embed
        if highres_images:
            page_content += f"\n### Flowcharts on Page {page_num + 1}\n\n"
            for img, img_path in highres_images:
                img_name = img['filename'].replace('.png', '').replace('.jpeg', '').replace('.jpg', '')
                page_content += f"#### {img_name}\n\n"
                page_content += f"![{img_name}]({img['path']})\n\n"
                page_content += "**Structured Graph Data:**\n\n"
                try:
                    graph_json = bedrock_gen.analyze_image(str(img_path))
                    if graph_json:
                        page_content += "```json\n"
                        page_content += json.dumps(graph_json, indent=2, ensure_ascii=False)
                        page_content += "\n```\n\n"
                        print(f"  [Bedrock] ✅ {img_name}", end=" ")
                    else:
                        page_content += "```json\n{\"error\": \"Failed to generate graph JSON\"}\n```\n\n"
                        print(f"  [Bedrock] ❌ {img_name}", end=" ")
                except Exception as e:
                    page_content += f"```json\n{{\"error\": \"{str(e)}\"}}\n```\n\n"
                    print(f"  [Bedrock] ❌ {img_name}", end=" ")
        
        all_content.append(page_content)
        print(f"✓ (Images: {len(images)} Tables: {len(all_tables)} Flowcharts: {len(highres_images)})")
    
    # Generate final Markdown
    title = pdf_path.stem.replace('_', ' ')
    header = md_formatter.format_document_header(title)
    final_md = header + "\n\n" + "\n\n".join(all_content)
    
    # Save
    output_file = output_dir / f"{pdf_path.stem}.md"
    output_file.write_text(final_md, encoding='utf-8')
    
    print(f"\n✅ Completed! Output: {output_file}")
    doc.close()
def _extract_table_name(table_data, page_text, page_num, table_index):
    """Extract table name from table data or context"""
    if not table_data:
        return None
    
    # First, find explicit section titles from page text
    # These titles usually appear before tables
    import re
    
    # Find common property title patterns
    section_patterns = [
        r'(Rheological properties)',
        r'(Mechanical properties[^)]*(?:\([^)]+\))?)',
        r'(Thermal properties)',
        r'(Processing (?:conditions|and drying conditions)[^a-z]*)',
        r'(Electrical properties)',
        r'(Optical properties)',
        r'(Physical properties)',
        r'(Other properties[^)]*(?:\([^)]+\))?)',
    ]
    
    # Find these titles in page text
    found_sections = []
    for pattern in section_patterns:
        matches = re.finditer(pattern, page_text, re.IGNORECASE)
        for match in matches:
            found_sections.append({
                'name': match.group(1),
                'pos': match.start()
            })
    
    # Sort by position
    found_sections.sort(key=lambda x: x['pos'])
    
    # If found sections match table index, return corresponding section name
    if table_index < len(found_sections):
        return found_sections[table_index]['name']
    
    # Fallback: infer from table content
    table_text = ' '.join([' '.join([str(cell) for cell in row]) for row in table_data[:3]]).lower()
    
    category_keywords = {
        'melt volume': 'Rheological Properties',
        'tensile modulus': 'Mechanical Properties',
        'yield stress': 'Mechanical Properties',
        'flexural': 'Mechanical Properties',
        'temperature of deflection': 'Thermal Properties',
        'vicat': 'Thermal Properties',
        'injection molding': 'Processing Conditions',
        'mold temperature': 'Processing Conditions',
        'drying': 'Drying Conditions',
    }
    
    for keyword, name in category_keywords.items():
        if keyword in table_text:
            return name
    
    return None

def _is_table_continuation(prev_table_data, curr_table_data):
    """
    Determine if the current table is a continuation of the previous page's table

    Determination criteria:
    1. Same number of columns (ignoring empty columns)
    2. Similar content types in the first few columns (e.g., first column are all long text, second column are all numbers)
    3. If the first row is a duplicate header (same as the previous page's table header), also considered a continuation
    """
    if not prev_table_data or not curr_table_data:
        return False
    
    # Get count of non-empty columns (ignore completely empty or None columns)
    def count_non_empty_columns(table_data):
        if not table_data or not table_data[0]:
            return 0
        col_count = len(table_data[0])
        non_empty_cols = 0
        for col_idx in range(col_count):
            has_content = False
            for row in table_data[:min(5, len(table_data))]:  # Check first 5 rows
                if col_idx < len(row) and row[col_idx] and str(row[col_idx]).strip():
                    has_content = True
                    break
            if has_content:
                non_empty_cols += 1
        return non_empty_cols
    
    prev_cols = count_non_empty_columns(prev_table_data)
    curr_cols = count_non_empty_columns(curr_table_data)
    
    # Column count same or similar (allow ±1 difference, as border recognition may vary)
    if abs(prev_cols - curr_cols) > 1 or prev_cols == 0:
        return False
    
    # Check if current table's first row matches previous page's first row (duplicate header case)
    curr_first_row = [str(cell).strip().lower() for cell in curr_table_data[0]]
    prev_first_row = [str(cell).strip().lower() for cell in prev_table_data[0]]
    
    # If the first few cells are completely the same, it's a duplicate header
    if len(curr_first_row) >= 3 and len(prev_first_row) >= 3:
        matching_cells = sum(1 for i in range(min(3, len(curr_first_row), len(prev_first_row))) 
                           if curr_first_row[i] == prev_first_row[i] and curr_first_row[i])
        if matching_cells >= 2:  # At least 2 cells match
            return True
    
    # Check if current table's first row looks like a header row (but may not be continuation)
    first_row = curr_table_data[0]
    is_likely_new_header = True
    for cell in first_row[:min(3, len(first_row))]:
        cell_str = str(cell).strip()
        if not cell_str:
            continue
        # If has numbers or very long text, may not be new header
        if any(c.isdigit() for c in cell_str) or len(cell_str) > 50:
            is_likely_new_header = False
            break
    
    # If looks like new header and differs from previous page, may not be continuation
    if is_likely_new_header and all(len(str(cell).strip()) < 30 for cell in first_row if cell):
        # But if just repeating generic words like "Substance", may still be continuation
        generic_headers = ['substance', 'cas-no', 'basis', 'type', 'value', 'remarks', 'ceiling', 'limit']
        first_row_lower = [str(cell).strip().lower() for cell in first_row]
        matching_generic = sum(1 for cell in first_row_lower if any(gh in cell for gh in generic_headers))
        
        # If most are generic header words, may be continuation
        if matching_generic >= min(3, len(first_row_lower)):
            return True
        
        return False
    
    # Check if column content types are similar
    for col_idx in range(min(2, curr_cols)):
        prev_col_samples = [str(row[col_idx]) for row in prev_table_data[-3:] if col_idx < len(row)]
        curr_col_samples = [str(row[col_idx]) for row in curr_table_data[1:4] if col_idx < len(row)]  # Skip first row
        
        if not prev_col_samples or not curr_col_samples:
            continue
        
        # Check if both columns contain similar content patterns
        prev_has_nums = any(any(c.isdigit() for c in s) for s in prev_col_samples)
        curr_has_nums = any(any(c.isdigit() for c in s) for s in curr_col_samples)
        
        prev_avg_len = sum(len(s) for s in prev_col_samples) / max(1, len(prev_col_samples))
        curr_avg_len = sum(len(s) for s in curr_col_samples) / max(1, len(curr_col_samples))
        
        # If content type differences are too large, may not be continuation
        if (prev_has_nums != curr_has_nums) or abs(prev_avg_len - curr_avg_len) > 50:
            return False
    
    # If passed all checks, consider it a continuation
    return True

def _analyze_table_structure(table_data):
    """Analyze table structure and orientation"""
    if not table_data or len(table_data) < 2:
        return None
    
    rows = len(table_data)
    cols = len(table_data[0]) if table_data[0] else 0
    
    # Detect table header
    first_row = table_data[0]
    has_header = any(cell and len(str(cell).strip()) > 0 for cell in first_row)
    
    # Detect table type
    if cols == 2:
        # Check if it's a glossary/terminology table
        first_col_avg = sum(len(str(row[0])) for row in table_data if row[0]) / max(1, rows)
        if first_col_avg < 30:
            return f"Glossary table ({rows} terms, 2 columns)"
    
    # Detect numerical density
    numeric_cells = sum(1 for row in table_data for cell in row if cell and any(c.isdigit() for c in str(cell)))
    total_cells = rows * cols
    numeric_ratio = numeric_cells / max(1, total_cells)
    
    if numeric_ratio > 0.4:
        return f"Data table ({rows}×{cols}, {int(numeric_ratio*100)}% numeric)"
    elif has_header:
        return f"Structured table ({rows}×{cols} with headers)"
    else:
        return f"Table ({rows}×{cols})"

if __name__ == "__main__":
    if len(sys.argv) > 1:
        process_pdf(sys.argv[1])
    else:
        # Process all PDFs in data_input/
        input_dir = Path(__file__).parent / "data_input"
        pdfs = sorted(input_dir.glob("*.pdf"))
        if pdfs:
            print(f"📂 Found {len(pdfs)} PDF(s) in {input_dir}\n")
            for pdf in pdfs:
                process_pdf(str(pdf))
        else:
            print(f"❌ No PDF files found in {input_dir}")
