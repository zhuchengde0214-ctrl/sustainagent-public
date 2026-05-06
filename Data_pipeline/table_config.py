"""
Table Conversion Configuration

Configuration for PDF table extraction and Markdown conversion.
Adjust these parameters to optimize for your specific industrial documents.
"""

# ============================================================================
# Table Detection Parameters
# ============================================================================

# Table detection strategy
# Options: "lines_strict", "lines", "text"
# "lines_strict" - Most strict, best for tables with clear borders
# "lines" - Moderate strictness
# "text" - Based on text alignment (for borderless tables)
VERTICAL_STRATEGY = "lines_strict"
HORIZONTAL_STRATEGY = "lines_strict"

# Tolerance parameters
# These values control the precision of table line detection
SNAP_TOLERANCE = 3.0      # Distance to snap to nearby lines
JOIN_TOLERANCE = 3.0      # Distance to join close lines
EDGE_MIN_LENGTH = 3.0     # Minimum edge length to consider

# ============================================================================
# Markdown Formatting Parameters
# ============================================================================

# Table quality filtering
MIN_TABLE_ROWS = 2              # Minimum rows including header
MIN_NON_EMPTY_CELLS = 3         # Minimum non-empty cells required

# Cell content handling
REPLACE_NEWLINES_WITH = " "     # Replace newlines in cells with this character
COLLAPSE_SPACES = True          # Collapse multiple spaces into one
ESCAPE_PIPE_CHARS = True        # Escape pipe characters that break table structure

# ============================================================================
# Section Header Detection
# ============================================================================

# Section header keywords
# Lines containing these words may be identified as section headers
SECTION_KEYWORDS = [
    'properties', 'property', 'conditions', 'behavior', 'characteristics',
    'data', 'information', 'specification', 'specifications', 'parameters', 
    'values', 'rheological', 'thermal', 'mechanical', 'processing', 
    'physical', 'chemical', 'electrical', 'optical', 'general'
]

# Exclude these common table column headers from being section headers
TABLE_COLUMN_HEADERS = [
    'Property', 'Test Condition', 'Unit', 'Standard', 'Value', 'typical Value',
    'Method', 'Norm', 'Result', 'Parameter', 'Description'
]

# Section header filtering
MIN_SECTION_LENGTH = 5          # Minimum section title length
MAX_NUMERIC_INDICATORS = 2      # Maximum allowed numeric indicators

# Numeric/unit indicators
# Lines containing too many of these won't be identified as section headers
NUMERIC_INDICATORS = [
    '°C', 'MPa', 'mm', 'ISO', 'bar', 'kJ', 'kg', 'N/', '%', '=',
    'cm', 'μm', 'nm', 'Pa', 'GPa', 'kPa', 'V', 'A', 'W', 'Hz'
]

# ============================================================================
# Output Format Options
# ============================================================================

# Create separate folder for each PDF
CREATE_SEPARATE_FOLDERS = True

# Include metadata file
INCLUDE_METADATA = True

# Markdown heading levels
FILE_HEADING_LEVEL = 1          # Filename heading level
PAGE_HEADING_LEVEL = 2          # Page number heading level
SECTION_HEADING_LEVEL = 3       # Section title heading level

# ============================================================================
# Debug and Logging
# ============================================================================

# Verbose output
VERBOSE = True

# Show table detection warnings
SHOW_WARNINGS = True

# Save table bounding box info for debugging
DEBUG_SAVE_BBOX = False
