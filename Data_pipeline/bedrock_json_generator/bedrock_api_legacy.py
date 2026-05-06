"""
Generate Architecture Graph JSON using AWS Bedrock

Tech Stack:
- Simple Mode: langchain-aws (ChatBedrock) - Single API call
- Workflow Mode: langgraph - Multi-step processing, state management, error retry
"""

import json
import base64
from pathlib import Path
from typing import Optional, Dict
import time
import re

# Import configuration
from bedrock_config import (
    USE_LANGGRAPH,
    BEDROCK_REGION, 
    BEDROCK_MODEL_ID,
    TEMPERATURE,
    MAX_TOKENS
)
from prompts import GRAPH_JSON_PROMPT

# Paths relative to this file
BASE_DIR = Path(__file__).parent.parent          # .../sustainagent/Data
DEFAULT_IMAGE_DIR = BASE_DIR / "data_output"     # .../Data/data_output
DEFAULT_OUTPUT_DIR = Path(__file__).parent / "json_output"  # .../bedrock_json_generator/json_output


class BedrockMermaidGenerator:
    """Generate structured graph JSON using AWS Bedrock"""
    
    def __init__(self):
        self.temperature = TEMPERATURE
        self.max_tokens = MAX_TOKENS
        self.use_langgraph = False  # Default value, will be updated during initialization
        
        # Initialize Bedrock client
        self._init_bedrock()
    
    def _init_bedrock(self):
        """Initialize AWS Bedrock client"""
        try:
            if USE_LANGGRAPH:
                # Option 2: Use LangGraph workflow (for complex multi-step processing)
                from langgraph.prebuilt import create_react_agent
                from langchain_aws import ChatBedrockConverse
                
                # Use ChatBedrockConverse (more modern API)
                llm = ChatBedrockConverse(
                    region_name=BEDROCK_REGION,
                    model=BEDROCK_MODEL_ID,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                )
                
                # Create ReAct Agent (extensible tool calling)
                self.client = create_react_agent(llm, tools=[])
                self.use_langgraph = True
            else:
                # Option 1: Simple API call (Recommended - Current needs)
                from langchain_aws import ChatBedrock
                
                self.client = ChatBedrock(
                    region_name=BEDROCK_REGION,
                    model_id=BEDROCK_MODEL_ID,
                    model_kwargs=dict(
                        temperature=self.temperature, 
                        max_tokens=self.max_tokens
                    ),
                )
                self.use_langgraph = False
            
            self.model = BEDROCK_MODEL_ID
        except ImportError as e:
            if "langgraph" in str(e):
                raise ImportError("Please install: pip install langgraph langchain-aws boto3")
            else:
                raise ImportError("Please install: pip install langchain-aws boto3")
    
    def encode_image(self, image_path: str) -> str:
        """Encode image to base64"""
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode('utf-8')
    
    def generate_graph_json_prompt(self) -> str:
        """Return the graph JSON prompt template (defined in prompts.py)"""
        return GRAPH_JSON_PROMPT
    
    def analyze_image_for_graph_json(self, image_path: str) -> Optional[Dict]:
        """Analyze image and generate structured graph JSON"""
        try:
            start_time = time.time()
            
            from langchain_core.messages import HumanMessage
            
            base64_image = self.encode_image(image_path)
            
            # Detect image format
            ext = Path(image_path).suffix.lower()
            media_type = {
                '.jpg': 'image/jpeg',
                '.jpeg': 'image/jpeg',
                '.png': 'image/png',
                '.gif': 'image/gif',
                '.webp': 'image/webp'
            }.get(ext, 'image/jpeg')
            
            message = HumanMessage(
                content=[
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": base64_image,
                        },
                    },
                    {
                        "type": "text",
                        "text": self.generate_graph_json_prompt()
                    }
                ]
            )
            
            response = self.client.invoke([message])
            elapsed = time.time() - start_time
            
            # Extract JSON from response
            return self.extract_json(response.content)
            
        except Exception as e:
            return None
    
    def extract_json(self, text: str) -> Optional[Dict]:
        """Extract JSON object from API response"""
        # Try to find JSON in code block
        json_match = re.search(r'```(?:json)?\s*({.*?})\s*```', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass
        
        # Try to find JSON directly
        json_match = re.search(r'{.*}', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass
        
        return None
    
    def process_images(self,
                      image_dir: Optional[str] = None,
                      output_dir: Optional[str] = None,
                      min_width: int = 300,
                      min_height: int = 300,
                      limit: int = 10):
        """Process images in batch and save graph JSON"""

        image_path = Path(image_dir) if image_dir else DEFAULT_IMAGE_DIR
        output_path = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR
        output_path.mkdir(parents=True, exist_ok=True)

        if not image_path.exists():
            raise FileNotFoundError(f"Image directory not found: {image_path}")

        # Find all images
        image_files = []
        for ext in ['*.png', '*.jpg', '*.jpeg']:
            image_files.extend(image_path.glob(ext))

        # Filter by size
        from PIL import Image
        valid_images = []
        for img_file in image_files:
            try:
                with Image.open(img_file) as img:
                    if img.width >= min_width and img.height >= min_height:
                        valid_images.append(img_file)
            except:
                continue

        valid_images = sorted(valid_images)[:limit]

        print(f"\n� Image dir : {image_path}")
        print(f"📂 Output dir: {output_path}")
        print(f"📚 Found {len(valid_images)} valid images\n{'='*80}\n")

        # Process each image
        results = []
        success_count = 0

        for i, img_file in enumerate(valid_images, 1):
            print(f"[{i}/{len(valid_images)}] {img_file.name}")
            print("-" * 80)

            graph_json = self.analyze_image_for_graph_json(str(img_file))

            if graph_json:
                output_file = output_path / f"{img_file.stem}_graph.json"
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(graph_json, f, indent=2, ensure_ascii=False)

                print(f"   💾 Saved: {output_file.name}\n")
                results.append({
                    "image": img_file.name,
                    "output": str(output_file),
                    "success": True
                })
                success_count += 1
            else:
                results.append({
                    "image": img_file.name,
                    "success": False
                })
        
        # Save summary
        summary_file = output_path / "results_summary.json"
        with open(summary_file, 'w', encoding='utf-8') as f:
            json.dump({
                "provider": "bedrock",
                "model": self.model,
                "total": len(valid_images),
                "success": success_count,
                "results": results
            }, f, indent=2, ensure_ascii=False)
        
        print(f"\n{'='*80}\n")
        print(f"✅ Processing complete! Success: {success_count}/{len(valid_images)}")
        print(f"📄 Summary: {summary_file}")


def main():
    """Main function"""
    print("="*80)
    print("🎨 AWS Bedrock Architecture Graph JSON Generator")
    print("="*80)
    print()

    try:
        generator = BedrockMermaidGenerator()
        generator.process_images()
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
