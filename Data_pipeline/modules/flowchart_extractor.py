#!/usr/bin/env python3
"""
Simplified Flowchart Extractor
Extracts images from PDF and generates Mermaid code using AWS Bedrock
"""

from pathlib import Path
from typing import List, Dict, Optional
import io
import pymupdf
from PIL import Image


class  FlowchartExtractor:
    """Simple flowchart image extractor"""
    
    def __init__(self):
        # Higher thresholds to skip logos, icons, and small graphics
        self.min_width = 1000  # Minimum image width (flowcharts are usually larger)
        self.min_height = 1000  # Minimum image height
        
        # Known logo/icon sizes to ignore (width, height)
        self.ignore_sizes = [
            (600, 600),  # Common logo size
            (800, 800),  # Medium logos
        ]
    
    def extract_images(self, page: pymupdf.Page, page_num: int, output_dir: Path) -> List[Dict]:
        """
        Extract images from PDF page
        
        Args:
            page: PyMuPDF page object
            page_num: Page number (0-indexed)
            output_dir: Directory to save images
            
        Returns:
            List of image info dicts with path and metadata
        """
        images = []
        image_list = page.get_images()
        
        if not image_list:
            return images
        
        # Create images subdirectory
        image_dir = output_dir / "images"
        image_dir.mkdir(exist_ok=True)
        
        for img_index, img_info in enumerate(image_list):
            try:
                xref = img_info[0]
                
                # Extract image
                base_image = page.parent.extract_image(xref)
                image_bytes = base_image["image"]
                image_ext = base_image["ext"]
                
                # Check image size
                pil_image = Image.open(io.BytesIO(image_bytes))
                width, height = pil_image.size
                
                # Skip known logo/icon sizes
                if (width, height) in self.ignore_sizes:
                    continue
                
                # Skip small images (likely logos, icons)
                # Strategy: Allow wide/tall flowcharts, filter out small graphics
                min_dimension = min(width, height)
                max_dimension = max(width, height)
                
                # Skip tiny images (clear logos/icons)
                if max_dimension < 500:
                    continue
                
                # For medium-large images, check aspect ratio and minimum size
                # Allow if: long side >= 1000 AND short side >= 350 (catches wide flowcharts)
                if max_dimension >= 1000 and min_dimension >= 350:
                    pass  # Keep it
                # OR: both dimensions reasonably large (square-ish flowcharts)
                elif min_dimension >= 700 and max_dimension >= 700:
                    pass  # Keep it
                else:
                    continue  # Filter out
                
                # Save image
                filename = f"page{page_num + 1}_img{img_index + 1}.{image_ext}"
                filepath = image_dir / filename
                
                with open(filepath, "wb") as f:
                    f.write(image_bytes)
                
                # Store image info
                images.append({
                    'filename': filename,
                    'path': str(filepath.relative_to(output_dir)),
                    'width': width,
                    'height': height,
                    'page': page_num + 1,
                    'index': img_index + 1
                })
                
            except Exception as e:
                print(f"  ⚠️ Failed to extract image {img_index + 1}: {e}")
                continue
        
        return images
    
    def is_likely_flowchart(self, image_info: Dict) -> bool:
        """
        Simple heuristic to determine if image might be a flowchart
        
        Args:
            image_info: Image metadata dict
            
        Returns:
            True if likely a flowchart
        """
        width = image_info['width']
        height = image_info['height']
        
        # Flowcharts are usually:
        # - Not too small (already filtered in extract_images)
        # - Reasonable aspect ratio (not extremely wide/tall)
        # - Large enough to contain useful diagram
        
        aspect_ratio = width / height
        
        # Skip very wide or very tall images (likely banners/headers)
        if aspect_ratio > 3 or aspect_ratio < 0.33:
            return False
        
        # Flowcharts should be large (already filtered to 700x700+)
        # This is a sanity check
        area = width * height
        if area < 400000:  # Less than ~632x632
            return False
        
        return True


def generate_mermaid(image_path: str) -> Optional[str]:
    """
    Generate Mermaid code from flowchart image using AWS Bedrock
    
    Args:
        image_path: Absolute path to image file
        
    Returns:
        Mermaid code string or None if generation fails
    """
    try:
        import sys
        from pathlib import Path
        import importlib.util
        
        # Add bedrock_json_generator to path for imports
        mermaid_path = Path(__file__).parent.parent / "bedrock_json_generator"
        if str(mermaid_path) not in sys.path:
            sys.path.insert(0, str(mermaid_path))
        
        # Import BedrockMermaidGenerator
        spec = importlib.util.spec_from_file_location(
            "api_mermaid_generator",
            mermaid_path / "api_mermaid_generator.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        # Generate mermaid code
        generator = module.BedrockMermaidGenerator()
        result = generator.analyze_image(image_path)
        
        if result:
            mermaid_code = generator.extract_mermaid_code(result)
            return mermaid_code
            
    except Exception as e:
        print(f"  ⚠️ Mermaid generation failed: {e}")
    
    return None


# Add missing import
import io
