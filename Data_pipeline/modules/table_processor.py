#!/usr/bin/env python3
"""
Table Processor Module
Handles table detection, extraction, and validation from PDF pages.

Functions:
- extract_tables_from_page: Extract tables using pdfplumber
- reconstruct_table_from_text_blocks: Build table from text block positions
- clean_glossary_table: Convert multi-column glossaries to 2-column format
- is_valid_table: Validate table to filter false positives
"""

import pymupdf
from typing import List, Tuple, Optional, Dict
import cv2
import numpy as np

# Try to import pdfplumber for table extraction
try:
    import pdfplumber
    PDFPLUMBER_AVAILABLE = True
except ImportError:
    PDFPLUMBER_AVAILABLE = False

# Try to import configuration
try:
    import table_config as cfg
except ImportError:
    class cfg:
        VERTICAL_STRATEGY = "lines_strict"
        HORIZONTAL_STRATEGY = "lines_strict"
        SNAP_TOLERANCE = 3.0
        JOIN_TOLERANCE = 3.0
        EDGE_MIN_LENGTH = 3.0
        MIN_TABLE_ROWS = 2
        MIN_NON_EMPTY_CELLS = 3
        MIN_NON_EMPTY_CELLS = 3
        SECTION_KEYWORDS = ['properties', 'property', 'conditions', 'behavior']
        TABLE_COLUMN_HEADERS = ['Property', 'Test Condition', 'Unit', 'Standard', 'Value']


class TableProcessor:
    """Processes tables from PDF pages"""
    
    def __init__(self):
        """Initialize table processor"""
        self.config = cfg
    
    def extract_tables_from_page(self, pdf_path: str, page_num: int, strategy: str = "lines", pymupdf_page=None) -> List[dict]:
        """
        Extract tables from a specific PDF page with multiple strategies.
        
        Args:
            pdf_path: Path to PDF file
            page_num: Page number (0-indexed)
            strategy: Detection strategy - 'lines_strict', 'lines', 'texts', or 'auto'
            
        Returns:
            List of table dicts with 'data', 'bbox', and 'strategy' keys
        """
        if not PDFPLUMBER_AVAILABLE:
            return []
        
        tables = []
        
        try:
            with pdfplumber.open(pdf_path) as pdf:
                if page_num >= len(pdf.pages):
                    return []
                
                page = pdf.pages[page_num]
                
                # Define multiple detection strategies
                strategies_to_try = []
                
                if strategy == "auto":
                    # Try all strategies and combine results
                    strategies_to_try = [
                        ("lines_strict", {
                            "vertical_strategy": "lines_strict",
                            "horizontal_strategy": "lines_strict",
                            "snap_tolerance": 2.0,
                            "join_tolerance": 2.0,
                            "edge_min_length": 5.0,
                            "intersection_tolerance": 2.0,
                        }),
                        ("lines", {
                            "vertical_strategy": "lines",
                            "horizontal_strategy": "lines",
                            "snap_tolerance": 3.0,
                            "join_tolerance": 3.0,
                            "edge_min_length": 3.0,
                            "intersection_tolerance": 3.0,
                        }),
                        ("borderless", {
                            "vertical_strategy": "text",
                            "horizontal_strategy": "text",
                            "snap_tolerance": 8.0,
                            "join_tolerance": 8.0,
                            "intersection_tolerance": 5.0,
                        }),
                        ("texts", {
                            "vertical_strategy": "text",
                            "horizontal_strategy": "text",
                            "snap_tolerance": 5.0,
                            "join_tolerance": 5.0,
                            "intersection_tolerance": 5.0,
                        })
                    ]
                elif strategy == "lines_strict":
                    strategies_to_try = [("lines_strict", {
                        "vertical_strategy": "lines_strict",
                        "horizontal_strategy": "lines_strict",
                        "snap_tolerance": 2.0,
                        "join_tolerance": 2.0,
                        "edge_min_length": 5.0,
                    })]
                elif strategy == "lines":
                    strategies_to_try = [("lines", {
                        "vertical_strategy": "lines",
                        "horizontal_strategy": "lines",
                        "snap_tolerance": 3.0,
                        "join_tolerance": 3.0,
                        "edge_min_length": 3.0,
                    })]
                elif strategy == "texts":
                    strategies_to_try = [("texts", {
                        "vertical_strategy": "text",
                        "horizontal_strategy": "text",
                        "snap_tolerance": 5.0,
                        "join_tolerance": 5.0,
                    })]
                else:
                    # Default to lines strategy
                    strategies_to_try = [("lines", {
                        "vertical_strategy": "lines",
                        "horizontal_strategy": "lines",
                        "snap_tolerance": 3.0,
                        "join_tolerance": 3.0,
                        "edge_min_length": 3.0,
                    })]
                
                # Try each strategy
                seen_tables = set()
                for strat_name, table_settings in strategies_to_try:
                    try:
                        detected_tables = page.find_tables(table_settings=table_settings)
                        
                        for table in detected_tables:
                            table_data = table.extract()
                            # Strict validation: must have at least 2 rows and valid structure
                            if table_data and len(table_data) >= self.config.MIN_TABLE_ROWS:
                                # Create unique key for deduplication
                                table_key = (table.bbox, len(table_data), len(table_data[0]) if table_data else 0)
                                
                                if table_key not in seen_tables:
                                    # Additional check: must have actual table structure
                                    if self.is_valid_table(table_data, table.bbox, (0, 0, page.width, page.height)):
                                        # For sustainability forms, try to reconstruct from text blocks for better column separation
                                        table_type = self._detect_table_type(table_data)
                                        if table_type == "sustainability_form" and pymupdf_page:
                                            # Try to reconstruct with text block positions for better Supplier/Recipient separation
                                            try:
                                                reconstructed = self._reconstruct_sustainability_form(pymupdf_page, table.bbox)
                                                if reconstructed and len(reconstructed) >= 2:
                                                    table_data = reconstructed
                                            except Exception as e:
                                                # If reconstruction fails, keep original data
                                                import traceback
                                                print(f"  Note: Sustainability form reconstruction failed: {e}")
                                                print(f"  Error details: {traceback.format_exc()}")
                                                pass
                                        
                                        tables.append({
                                            'data': table_data,
                                            'bbox': table.bbox,
                                            'strategy': strat_name
                                        })
                                    seen_tables.add(table_key)
                    except Exception as e:
                        print(f"  Warning: Strategy '{strat_name}' failed on page {page_num + 1}: {e}")
                        continue
        
        except Exception as e:
            print(f"  Warning: Table extraction failed on page {page_num + 1}: {e}")
        
        return tables
    
    def _reconstruct_sustainability_form(self, page, bbox: Tuple) -> Optional[List[List[str]]]:
        """
        Reconstruct sustainability declaration form with proper Supplier/Recipient column separation.
        Also detects checked checkboxes and marks them in the output.
        
        Args:
            page: PyMuPDF page object  
            bbox: Table bounding box
            
        Returns:
            Reconstructed table data with 2 main columns (left for Supplier, right for Recipient)
        """
        # Render page region as image for checkbox detection
        mat = pymupdf.Matrix(2.0, 2.0)  # 2x scale for better detection
        pix = page.get_pixmap(matrix=mat, clip=bbox)
        img_data = pix.tobytes("png")
        
        # Convert to OpenCV format
        nparr = np.frombuffer(img_data, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        # Detect checkboxes
        checkboxes = self._detect_checkboxes_in_region(img)
        
        # Get all text with positions
        text_dict = page.get_text("dict")
        
        # Collect text spans within bbox
        spans = []
        for block in text_dict.get('blocks', []):
            if block.get('type') == 0:  # Text block
                for line in block.get('lines', []):
                    for span in line.get('spans', []):
                        span_bbox = span['bbox']
                        # Check if span is within table bbox
                        if (bbox[0] <= span_bbox[0] <= bbox[2] and 
                            bbox[1] <= span_bbox[1] <= bbox[3]):
                            spans.append({
                                'text': span['text'].strip(),
                                'x0': span_bbox[0],
                                'x1': span_bbox[2],
                                'y0': span_bbox[1],
                                'y1': span_bbox[3],
                                'size': span.get('size', 10)
                            })
        
        if not spans:
            return None
        
        # Find center x position (split point between Supplier and Recipient)
        # Look for "Supplier" and "Recipient" text to determine columns
        supplier_x = None
        recipient_x = None
        for span in spans:
            if 'Supplier' in span['text']:
                supplier_x = span['x0']
            if 'Recipient' in span['text']:
                recipient_x = span['x0']
        
        # Use middle of bbox as fallback
        if supplier_x and recipient_x:
            center_x = (supplier_x + recipient_x) / 2
        else:
            center_x = (bbox[0] + bbox[2]) / 2
        
        # Group spans by rows (y position)
        rows_dict = {}
        for span in spans:
            y = round(span['y0'], 0)  # Round to nearest pixel
            if y not in rows_dict:
                rows_dict[y] = {'left': [], 'right': []}
            
            # Assign to left or right column based on x position
            if span['x0'] < center_x:
                rows_dict[y]['left'].append(span)
            else:
                rows_dict[y]['right'].append(span)
        
        # Sort rows by y position
        sorted_rows = sorted(rows_dict.items())
        
        # Build table data with checkbox markers
        # First, identify title-based groups for right column checkboxes
        groups = self._identify_checkbox_groups(sorted_rows, checkboxes, bbox, center_x)
        
        table_data = []
        for y, cols in sorted_rows:
            # Sort spans within each column by x position
            left_spans = sorted(cols['left'], key=lambda x: x['x0'])
            right_spans = sorted(cols['right'], key=lambda x: x['x0'])
            
            # Build text with checkbox markers, using group information
            left_text = self._build_text_simple(left_spans)
            right_text = self._build_text_with_group_checkmarks(right_spans, checkboxes, bbox, groups)
            
            # Only add row if it has content
            if left_text or right_text:
                table_data.append([left_text, right_text])
        
        return table_data if table_data else None
    
    def _identify_checkbox_groups(self, sorted_rows, checkboxes, bbox, center_x):
        """
        Identify checkbox groups based on table structure.
        A group consists of checkboxes in the right column that belong to the same left-column title.
        
        New Strategy:
        1. Scan rows from top to bottom
        2. When we see a title in left column, start a new group
        3. All subsequent checkboxes (until next title) belong to that group
        4. Return mapping: checkbox_id -> (group_id, checkboxes_in_group)
        
        Args:
            sorted_rows: Sorted list of (y, {left: [], right: []})
            checkboxes: List of detected checkboxes
            bbox: Table bounding box
            center_x: X coordinate separating left/right columns
            
        Returns:
            Dict mapping checkbox_id to (group_id, checkboxes_in_group)
        """
        # First, assign each checkbox to a row based on y position
        checkbox_to_row = {}
        for cb in checkboxes:
            cb_y = cb['y'] + bbox[1]
            cb_x = cb['x'] + bbox[0]
            # Find closest row
            best_row_idx = None
            min_dist = float('inf')
            for i, (row_y, cols) in enumerate(sorted_rows):
                dist = abs(cb_y - row_y)
                if dist < min_dist and cb_x > center_x:  # Must be in right column
                    min_dist = dist
                    best_row_idx = i
            if best_row_idx is not None and min_dist < 15:
                checkbox_to_row[id(cb)] = (best_row_idx, cb)
        
        # First pass: identify title rows and their positions
        title_rows = []  # List of (row_idx, title_text, left_text)
        for i, (y, cols) in enumerate(sorted_rows):
            left_spans = cols['left']
            left_text = ' '.join(span['text'] for span in left_spans).strip()
            left_lower = left_text.lower()
            
            # Check if this is a major title
            major_keywords = [
                'raw material category',
                'percentage of certified',
                'type of recycling',
                'chain of custody option',
                'recycling operation'
            ]
            
            for keyword in major_keywords:
                if keyword in left_lower:
                    title_rows.append((i, left_text[:40]))
                    break
        
        # Second pass: assign checkboxes to title groups
        # Strategy: Each checkbox belongs to the closest title (within +/- 5 rows)
        groups = {}  # checkbox_id -> (group_id, all_checkboxes_in_group)
        group_checkboxes = {i: [] for i in range(len(title_rows))}  # group_id -> checkboxes
        
        for cb_id, (row_idx, cb) in checkbox_to_row.items():
            # Find closest title (within reasonable distance)
            best_title_idx = None
            min_dist = float('inf')
            
            for title_idx, (title_row_idx, title_text) in enumerate(title_rows):
                # Allow checkboxes within +/- 5 rows of title
                dist = abs(row_idx - title_row_idx)
                if dist <= 10 and dist < min_dist:
                    min_dist = dist
                    best_title_idx = title_idx
            
            if best_title_idx is not None:
                group_checkboxes[best_title_idx].append(cb)
        
        # Build final groups mapping
        for group_id, cbs in group_checkboxes.items():
            if cbs:
                for cb in cbs:
                    groups[id(cb)] = (group_id, cbs)
        
        return groups
    
    def _build_text_simple(self, spans: List[Dict]) -> str:
        """Build text from spans without checkbox processing."""
        if not spans:
            return ""
        return ' '.join(span['text'] for span in spans if span['text'])
    
    def _build_text_with_group_checkmarks(self, spans: List[Dict], checkboxes: List[Dict], 
                                         bbox: Tuple, groups: Dict) -> str:
        """
        Build text from spans and add checkbox markers based on group-level comparison.
        Within each title group, only the checkbox with highest inner_fill is marked checked.
        
        Args:
            spans: List of text spans
            checkboxes: List of detected checkboxes
            bbox: Table bounding box
            groups: Dict mapping checkbox_id to (group_id, checkboxes_in_group)
            
        Returns:
            Text with checkbox markers
        """
        if not spans:
            return ""
        
        # Determine which checkboxes should be marked as checked
        checked_checkboxes = set()
        processed_groups = set()
        
        for cb_id, (group_id, group_cbs) in groups.items():
            if group_id not in processed_groups:
                # Find checkbox with highest inner_fill in this group
                # Even if there's only one checkbox, mark it as checked
                best_cb = max(group_cbs, key=lambda x: x.get('inner_fill', 0))
                checked_checkboxes.add(id(best_cb))
                processed_groups.add(group_id)
        
        # Build text with markers
        text_parts = []
        for span in spans:
            text = span['text']
            span_x = span['x0'] - bbox[0]
            span_y = (span['y0'] + span['y1']) / 2 - bbox[1]
            
            # Find checkbox to the left of this text
            nearest_cb = None
            min_dist = float('inf')
            
            for cb in checkboxes:
                x_dist = span_x - (cb['x'] + cb['width'])
                y_dist = abs(span_y - (cb['y'] + cb['height'] / 2))
                
                if 0 <= x_dist <= 50 and y_dist <= 15:
                    dist = x_dist + y_dist
                    if dist < min_dist:
                        min_dist = dist
                        nearest_cb = cb
            
            # Add checkbox marker if found
            if nearest_cb:
                if id(nearest_cb) in checked_checkboxes:
                    text = "☑ " + text
                else:
                    text = "☐ " + text
            
            text_parts.append(text)
        
        return ' '.join(text_parts)
    
    def _detect_checkboxes_in_region(self, img: np.ndarray) -> List[Dict]:
        """
        Detect checkboxes and determine if they are checked using dynamic threshold.
        Logic: Compare inner fill vs border fill to distinguish checked from empty boxes.
        
        Args:
            img: OpenCV image (BGR format)
            
        Returns:
            List of checkbox dict with x, y, checked status
        """
        if img is None or img.size == 0:
            return []
        
        # Convert to grayscale
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        
        # Use Canny edge detection to find box outlines
        edges = cv2.Canny(gray, 50, 150)
        
        # Dilate slightly to connect nearby edges
        kernel = np.ones((3, 3), np.uint8)
        dilated = cv2.dilate(edges, kernel, iterations=1)
        
        # Find contours
        contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        checkboxes = []
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            
            # Filter by size - checkboxes are small squares (scaled 2x, so 16-60 pixels)
            if 16 <= w <= 60 and 16 <= h <= 60:
                aspect_ratio = float(w) / h
                # Check if roughly square
                if 0.7 <= aspect_ratio <= 1.3:
                    # Extract checkbox region from original grayscale
                    # Use larger padding to analyze the full box including border
                    y1 = max(0, y)
                    y2 = min(gray.shape[0], y + h)
                    x1 = max(0, x)
                    x2 = min(gray.shape[1], x + w)
                    
                    if y2 > y1 and x2 > x1:
                        box_region = gray[y1:y2, x1:x2]
                        
                        # Use adaptive threshold to detect marks
                        try:
                            box_thresh = cv2.adaptiveThreshold(
                                box_region, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                cv2.THRESH_BINARY_INV, 11, 2
                            )
                        except:
                            _, box_thresh = cv2.threshold(box_region, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
                        
                        # Calculate fill ratio for entire box (including border)
                        total_fill = cv2.countNonZero(box_thresh) / (box_region.shape[0] * box_region.shape[1])
                        
                        # Now extract INNER region (skip border - typically 2-4 pixels)
                        border = max(3, min(w, h) // 5)  # Dynamic border based on box size
                        inner_y1 = border
                        inner_y2 = box_region.shape[0] - border
                        inner_x1 = border
                        inner_x2 = box_region.shape[1] - border
                        
                        is_checked = False
                        inner_fill = 0.0
                        
                        if inner_y2 > inner_y1 and inner_x2 > inner_x1:
                            inner_region = box_thresh[inner_y1:inner_y2, inner_x1:inner_x2]
                            inner_fill = cv2.countNonZero(inner_region) / (inner_region.shape[0] * inner_region.shape[1])
                            
                            # Key insight: Empty checkboxes have low inner fill (< 0.35)
                            # Checked checkboxes have actual marks, so inner fill is higher (> 0.45)
                            # Threshold tuned to balance false positives/negatives
                            is_checked = inner_fill > 0.45
                        
                        # Scale back to original coordinates
                        checkboxes.append({
                            'x': x / 2.0,
                            'y': y / 2.0,
                            'width': w / 2.0,
                            'height': h / 2.0,
                            'checked': is_checked,
                            'fill_ratio': round(total_fill, 3),
                            'inner_fill': round(inner_fill, 3)  # Add for debugging
                        })
        
        return checkboxes
    
    
    def reconstruct_table_from_text_blocks(self, page, bbox: Tuple[float, float, float, float]) -> Optional[List[List[str]]]:
        """
        Reconstruct table by analyzing text block positions within a bbox.
        Handles tables with poor column alignment by spatial analysis.
        
        Args:
            page: PyMuPDF page object
            bbox: Bounding box (x0, y0, x1, y1)
            
        Returns:
            2D list of table cells, or None if reconstruction failed
        """
        # Get text blocks with position information
        blocks = page.get_text("dict")["blocks"]
        
        # Filter blocks within the table bbox
        table_blocks = []
        for block in blocks:
            if block.get('lines'):
                for line in block['lines']:
                    line_bbox = line['bbox']
                    # Check if line is within table bbox
                    if (bbox[0] <= line_bbox[0] <= bbox[2] and 
                        bbox[1] <= line_bbox[1] <= bbox[3]):
                        
                        # Extract text and position for each span
                        line_items = []
                        for span in line['spans']:
                            text = span['text'].strip()
                            if text:
                                line_items.append({
                                    'text': text,
                                    'x0': span['bbox'][0],
                                    'x1': span['bbox'][2],
                                    'y': span['bbox'][1],
                                    'y_bottom': span['bbox'][3],
                                    'size': span['size']
                                })
                        if line_items:
                            table_blocks.extend(line_items)
        
        if not table_blocks:
            return None
        
        # Sort by Y position first, then X position
        table_blocks.sort(key=lambda x: (x['y'], x['x0']))
        
        # Group items by Y coordinate (rows) with tolerance
        rows = self._group_into_rows(table_blocks)
        
        if not rows:
            return None
        
        # Determine column positions from header row
        columns = self._detect_columns(rows)
        
        if not columns:
            return None
        
        # Build table by assigning each item to a column
        table_data = self._assign_cells_to_columns(rows, columns)
        
        return table_data
    
    def _group_into_rows(self, table_blocks: List[dict]) -> List[List[dict]]:
        """
        Group text blocks into rows based on Y coordinate overlap.
        Handles subscripts and superscripts.
        """
        rows = []
        current_row = []
        current_y_range = None
        
        for item in table_blocks:
            if current_y_range is None:
                current_row = [item]
                current_y_range = (item['y'], item['y_bottom'])
            else:
                y_min, y_max = current_y_range
                item_y_min, item_y_max = item['y'], item['y_bottom']
                
                # Calculate overlap
                overlap_start = max(y_min, item_y_min)
                overlap_end = min(y_max, item_y_max)
                overlap = overlap_end - overlap_start
                
                # Check if subscript/superscript
                avg_y_dist = abs(item['y'] - y_min)
                is_subscript = item['size'] < 8 and avg_y_dist < 10
                
                # Increased tolerance from 2 to 6 pixels for better multi-line cell handling
                if overlap > 6 or is_subscript:
                    # Same row
                    current_row.append(item)
                    current_y_range = (min(y_min, item_y_min), max(y_max, item_y_max))
                else:
                    # New row
                    if current_row:
                        current_row.sort(key=lambda x: x['x0'])
                        rows.append(current_row)
                    current_row = [item]
                    current_y_range = (item['y'], item['y_bottom'])
        
        if current_row:
            current_row.sort(key=lambda x: x['x0'])
            rows.append(current_row)
        
        return rows
    
    def _detect_columns(self, rows: List[List[dict]]) -> List[float]:
        """
        Detect column positions from rows with improved mixed-format handling.
        Uses statistical analysis across all rows for better column detection.
        """
        if not rows:
            return []
        
        # Collect all X positions from all rows
        all_x_positions = []
        for row in rows:
            for item in row:
                if item.get('size', 0) >= 8:  # Only consider normal-sized text
                    all_x_positions.append(round(item['x0']))
        
        if not all_x_positions:
            return []
        
        # Cluster X positions to find column boundaries
        all_x_positions.sort()
        columns = []
        
        # Use adaptive clustering tolerance based on data density
        tolerance = 12 if len(all_x_positions) < 20 else 8
        
        current_cluster = [all_x_positions[0]]
        
        for x_pos in all_x_positions[1:]:
            if x_pos - current_cluster[-1] <= tolerance:
                current_cluster.append(x_pos)
            else:
                # Add mean of cluster as column position
                if len(current_cluster) >= 2:  # Only consider columns with multiple occurrences
                    col_x = sum(current_cluster) // len(current_cluster)
                    columns.append(col_x)
                current_cluster = [x_pos]
        
        # Add last cluster
        if len(current_cluster) >= 2:
            col_x = sum(current_cluster) // len(current_cluster)
            columns.append(col_x)
        
        # Fallback: if no columns detected, use first row
        if not columns:
            # Look for header row in first 3 rows
            header_row = None
            for row in rows[:min(3, len(rows))]:
                normal_items = [item for item in row if item.get('size', 0) >= 8]
                if 3 <= len(normal_items) <= 10:
                    header_row = row
                    break
            
            if header_row:
                for item in header_row:
                    if item.get('size', 0) >= 8:
                        x_pos = round(item['x0'])
                        if not any(abs(x_pos - col) < 10 for col in columns):
                            columns.append(x_pos)
        
        return sorted(columns)
    
    def _assign_cells_to_columns(self, rows: List[List[dict]], columns: List[float]) -> List[List[str]]:
        """
        Assign text items to columns based on X position.
        Handles subscripts by checking X position continuity.
        """
        table_data = []
        
        for row in rows:
            table_row = [''] * len(columns)
            last_x1_by_col = {}
            
            for item in row:
                # Find closest column
                item_x = round(item['x0'])
                col_idx = 0
                min_dist = float('inf')
                for idx, col_x in enumerate(columns):
                    dist = abs(item_x - col_x)
                    if dist < min_dist:
                        min_dist = dist
                        col_idx = idx
                
                # Append text to cell
                if table_row[col_idx]:
                    last_x1 = last_x1_by_col.get(col_idx, 0)
                    # No space if adjacent (subscript pattern)
                    if abs(item['x0'] - last_x1) < 2:
                        table_row[col_idx] += item['text']
                    else:
                        table_row[col_idx] += ' ' + item['text']
                else:
                    table_row[col_idx] = item['text']
                
                last_x1_by_col[col_idx] = item['x1']
            
            table_data.append(table_row)
        
        return table_data
    
    def clean_glossary_table(self, table_data: List[List[str]]) -> List[List[str]]:
        """
        Convert multi-column glossary tables to 2-column format (term | definition).
        
        Args:
            table_data: Raw table data
            
        Returns:
            Cleaned table with 2 columns
        """
        if not table_data or len(table_data) == 0:
            return table_data
        
        cols = len(table_data[0])
        if cols < 3:
            return table_data
        
        # Check if looks like glossary (short first column)
        first_col_texts = [row[0] for row in table_data if row and row[0]]
        if not first_col_texts:
            return table_data
        
        avg_first_col_len = sum(len(str(t)) for t in first_col_texts) / len(first_col_texts)
        if avg_first_col_len > 40:
            return table_data
        
        # Merge columns 1+ into definition column
        cleaned_data = []
        for row in table_data:
            if not row:
                continue
            
            term = row[0] if row[0] else ""
            definition_parts = [str(cell).strip() for cell in row[1:] if cell and str(cell).strip()]
            definition = ' '.join(definition_parts)
            
            if term or definition:
                cleaned_data.append([term, definition])
        
        return cleaned_data
    
    def is_valid_table(self, table_data: List[List[str]], bbox: Tuple, page_bbox: Tuple) -> bool:
        """
        Validate if detected table is real or false positive.
        Handles different table types: data tables, description tables, test forms.
        Applies strict filtering to reject paragraph text split into fake tables.
        
        Args:
            table_data: Extracted table data
            bbox: Table bounding box
            page_bbox: Page bounding box
            
        Returns:
            True if valid table, False if false positive
        """
        if not table_data:
            return False
        
        rows = len(table_data)
        if rows == 0:
            return False
        
        cols = len(table_data[0]) if table_data[0] else 0
        
        # Rule 0: Reject paragraph text that was incorrectly split
        # Characteristic: many columns (>6), cells with very long text, inconsistent structure
        # BUT: Only apply strict validation for many-column tables if they show signs of being fake
        if cols > 6:
            # First check: does this have a clear header row? If yes, likely valid
            has_clear_header = False
            if rows >= 1:
                first_row = table_data[0]
                non_empty_headers = [cell for cell in first_row if cell and str(cell).strip() and str(cell).strip() != 'None']
                # If first row has multiple non-empty cells with reasonable text, it's likely a header
                if len(non_empty_headers) >= 3:
                    avg_header_len = sum(len(str(cell)) for cell in non_empty_headers) / len(non_empty_headers)
                    # Headers are typically short words/phrases (5-20 chars)
                    if 3 <= avg_header_len <= 30:
                        has_clear_header = True
            
            # If table has clear header, be more lenient
            if has_clear_header:
                # Only reject if there's extreme evidence of broken words
                broken_word_threshold = 0.30  # More lenient
            else:
                # No clear header, be strict
                broken_word_threshold = 0.15
            
            # Check if this looks like paragraph text split into many columns
            total_non_empty = sum(1 for row in table_data for cell in row if cell and str(cell).strip())
            avg_cell_length = sum(len(str(cell)) for row in table_data for cell in row if cell) / total_non_empty if total_non_empty > 0 else 0
            
            # Check for cells with broken words (word fragments) - STRONG indicator of false positive
            broken_word_count = 0
            total_cells_checked = 0
            
            for row in table_data[:min(20, rows)]:  # Check more rows for better accuracy
                for cell in row:
                    if cell:
                        cell_str = str(cell).strip()
                        total_cells_checked += 1
                        
                        # Detect broken words:
                        # 1. Single lowercase letters or very short words (< 3 chars)
                        # 2. Words that end with partial characters (like "Safet", "dat")
                        # 3. Mixed case fragments in middle of words
                        if len(cell_str) <= 2 and cell_str.isalpha():
                            broken_word_count += 1
                        elif len(cell_str) < 8:
                            # Check if it looks like a word fragment
                            # E.g., "Safet", "ty Data", "et accord"
                            if ' ' not in cell_str and cell_str[0].islower():
                                broken_word_count += 1
                            # Or starts with uppercase but ends abruptly
                            elif cell_str[0].isupper() and len(cell_str) < 6 and cell_str.isalpha():
                                # Could be a fragment like "Safet", "Sheet"
                                # But we need to be careful not to filter valid acronyms
                                if not cell_str.isupper():  # Not an acronym
                                    broken_word_count += 1
            
            # Use adaptive threshold based on whether we found a clear header
            if total_cells_checked > 0 and (broken_word_count / total_cells_checked) > broken_word_threshold:
                return False
            
            # Additional check: average cell length very short (only for tables without clear headers)
            if not has_clear_header and avg_cell_length < 8 and cols > 10:
                return False
            
            # Check for very inconsistent row structures (sign of fake tables)
            col_counts = [len(row) for row in table_data]
            col_variance = max(col_counts) - min(col_counts)
            if col_variance > 4:
                return False
        
        # Rule 1: Reasonable column count (allow up to 15 for complex form tables like sustainability declarations)
        # Forms with Supplier/Recipient side-by-side can have 12+ columns
        if cols > 15 or cols < 2:
            return False
        
        # Rule 2: Check fill ratio and structure consistency
        total_cells = rows * cols
        non_empty_cells = sum(1 for row in table_data for cell in row if cell and str(cell).strip())
        fill_ratio = non_empty_cells / total_cells if total_cells > 0 else 0
        
        # For tables with many rows, check if it's really structured data
        if rows > 15:
            # Long tables should have consistent column structure
            col_counts = [len(row) for row in table_data]
            if col_counts:
                # If column count varies too much, it's probably not a real table
                col_variance = max(col_counts) - min(col_counts)
                if col_variance > 2:
                    return False
                
                # Check if cells are mostly very long (paragraph indicator)
                long_cell_count = sum(1 for row in table_data for cell in row 
                                     if cell and len(str(cell)) > 60)
                if long_cell_count > (rows * cols * 0.3):  # >30% cells are very long
                    return False
        
        # Rule 3: Detect table type and apply specific validation
        table_type = self._detect_table_type(table_data)
        
        if table_type == "data_table":
            # Data tables: require numeric content
            numeric_count = sum(1 for row in table_data for cell in row 
                              if cell and any(char.isdigit() for char in str(cell)))
            if numeric_count >= 3:  # At least 3 cells with numbers
                return True
        
        elif table_type == "glossary":
            # Glossary/description tables: short first column + longer second
            first_col_texts = [row[0] for row in table_data if row and len(row) > 0 and row[0]]
            if first_col_texts and len(first_col_texts) >= 3:
                avg_first_col_len = sum(len(str(t)) for t in first_col_texts) / len(first_col_texts)
                if avg_first_col_len < 40:
                    return True
        
        elif table_type == "test_form":
            # Test forms: mixed content with property/condition/value structure
            header_keywords = ['property', 'test', 'condition', 'standard', 'value', 'unit', 'method']
            header_text = ' '.join([str(cell).lower() for cell in table_data[0]]) if table_data else ''
            if any(keyword in header_text for keyword in header_keywords):
                return True
        
        elif table_type == "sustainability_form":
            # Sustainability declaration forms: heavily merged cells, low fill ratio
            # Contains supplier/recipient info, certificate numbers, etc.
            return True
        
        # Rule 4: Minimum rows and cells
        if rows < self.config.MIN_TABLE_ROWS:
            return False
        
        if non_empty_cells < self.config.MIN_NON_EMPTY_CELLS:
            return False
        
        # Rule 5: General table validation - check structure consistency
        # A valid table should have consistent column counts
        col_counts = [len(row) for row in table_data]
        if col_counts:
            max_cols = max(col_counts)
            min_cols = min(col_counts)
            # Allow some variation but not too much
            if max_cols - min_cols <= 2:
                if fill_ratio > 0.4:  # Relaxed fill ratio for mixed format tables
                    return True
        
        return False
    
    def _detect_table_type(self, table_data: List[List[str]]) -> str:
        """
        Detect the type of table: data_table, glossary, test_form, or sustainability_form.
        
        Args:
            table_data: Table data to analyze
            
        Returns:
            Table type string
        """
        if not table_data or len(table_data) < 2:
            return "unknown"
        
        cols = len(table_data[0]) if table_data[0] else 0
        rows = len(table_data)
        
        # Check all text content for keywords
        all_text = ' '.join([str(cell).lower() for row in table_data for cell in row if cell])
        
        # Sustainability form indicators: Supplier, Recipient, Certificate, ISCC, Declaration
        sustainability_keywords = ['supplier', 'recipient', 'certificate', 'iscc', 'sustainability declaration', 
                                   'chain of custody', 'circular', 'bio-circular']
        sustainability_count = sum(1 for keyword in sustainability_keywords if keyword in all_text)
        if sustainability_count >= 3:  # At least 3 sustainability-related keywords
            return "sustainability_form"
        
        # Check header row for keywords
        header_text = ' '.join([str(cell).lower() for cell in table_data[0]]) if table_data else ''
        
        # Test form indicators
        test_keywords = ['property', 'test', 'condition', 'standard', 'value', 'unit', 'method', 'specification']
        if any(keyword in header_text for keyword in test_keywords):
            return "test_form"
        
        # Data table indicators: multiple columns with numeric content
        if cols >= 3:
            numeric_cells = sum(1 for row in table_data[1:] for cell in row 
                              if cell and any(char.isdigit() for char in str(cell)))
            total_data_cells = sum(len(row) for row in table_data[1:])
            if total_data_cells > 0 and (numeric_cells / total_data_cells) > 0.3:
                return "data_table"
        
        # Glossary indicators: 2-3 columns, short first column
        if 2 <= cols <= 3:
            first_col_texts = [row[0] for row in table_data[1:] if row and len(row) > 0 and row[0]]
            if first_col_texts:
                avg_len = sum(len(str(t)) for t in first_col_texts) / len(first_col_texts)
                if avg_len < 40:
                    return "glossary"
        
        return "unknown"
