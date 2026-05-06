"""
Test Script - Validate Environment Configuration and Functionality
"""

import os
import sys
from pathlib import Path


def check_imports():
    """Check if required packages are installed"""
    print("="*80)
    print("📦 Checking dependencies...")
    print("="*80)
    
    required_packages = {
        'langchain_aws': 'langchain-aws',
        'langgraph': 'langgraph',
        'boto3': 'boto3',
        'PIL': 'pillow',
        'cv2': 'opencv-python'
    }
    
    missing = []
    for module, package in required_packages.items():
        try:
            __import__(module)
            print(f"✅ {package}")
        except ImportError:
            print(f"❌ {package} - Not installed")
            missing.append(package)
    
    if missing:
        print(f"\n⚠️  Missing dependencies, please install: pip install {' '.join(missing)}")
        return False
    
    print("\n✅ All dependencies installed\n")
    return True


def check_aws_credentials():
    """Check AWS credential configuration"""
    print("="*80)
    print("🔐 Checking AWS credentials...")
    print("="*80)
    
    # Check config file
    aws_config = Path.home() / '.aws' / 'credentials'
    has_file = aws_config.exists()
    print(f"AWS config file (~/.aws/credentials): {'✅ Exists' if has_file else '❌ Does not exist'}")
    
    # Check environment variables
    has_key = bool(os.environ.get('AWS_ACCESS_KEY_ID'))
    has_secret = bool(os.environ.get('AWS_SECRET_ACCESS_KEY'))
    print(f"Environment variable AWS_ACCESS_KEY_ID: {'✅ Set' if has_key else '❌ Not set'}")
    print(f"Environment variable AWS_SECRET_ACCESS_KEY: {'✅ Set' if has_secret else '❌ Not set'}")
    
    # Check IAM Role (EC2)
    try:
        import boto3
        session = boto3.Session()
        credentials = session.get_credentials()
        if credentials:
            print(f"✅ Valid credentials detected: {credentials.method}")
            return True
    except Exception as e:
        pass
    
    if has_file or (has_key and has_secret):
        print("\n✅ AWS credentials configured\n")
        return True
    else:
        print("\n❌ AWS credentials not found")
        print("\nConfiguration methods:")
        print("  Method 1: aws configure")
        print("  Method 2: Set environment variables")
        print("    export AWS_ACCESS_KEY_ID='your-key'")
        print("    export AWS_SECRET_ACCESS_KEY='your-secret'")
        print("  Method 3: Attach IAM Role to EC2 instance\n")
        return False


def check_bedrock_access():
    """Test Bedrock access permissions"""
    print("="*80)
    print("🚀 Testing Bedrock access...")
    print("="*80)
    
    try:
        import boto3
        from bedrock_config import BEDROCK_REGION, BEDROCK_MODEL_ID
        
        client = boto3.client('bedrock-runtime', region_name=BEDROCK_REGION)
        print(f"Region: {BEDROCK_REGION}")
        print(f"Model: {BEDROCK_MODEL_ID}")
        
        # Simple test call
        print("\nAttempting to call Bedrock...")
        response = client.invoke_model(
            modelId=BEDROCK_MODEL_ID,
            body='{"anthropic_version":"bedrock-2023-05-31","max_tokens":10,"messages":[{"role":"user","content":"Hi"}]}'
        )
        
        print("✅ Bedrock connection successful!\n")
        return True
        
    except ImportError as e:
        print(f"❌ Import error: {e}\n")
        return False
    except Exception as e:
        error_msg = str(e)
        if 'NoCredentialsError' in error_msg:
            print("❌ AWS credentials not configured\n")
        elif 'AccessDeniedException' in error_msg:
            print("❌ Insufficient permissions, need bedrock:InvokeModel permission\n")
        elif 'ValidationException' in error_msg:
            print(f"❌ Invalid model ID or region not supported: {BEDROCK_MODEL_ID}\n")
        else:
            print(f"❌ Connection failed: {error_msg}\n")
        return False


def check_config():
    """Check configuration file"""
    print("="*80)
    print("⚙️  Checking configuration...")
    print("="*80)
    
    try:
        from bedrock_config import (
            USE_LANGGRAPH,
            BEDROCK_REGION,
            BEDROCK_MODEL_ID,
            TEMPERATURE,
            MAX_TOKENS
        )
        
        print(f"Workflow mode: {'LangGraph' if USE_LANGGRAPH else 'Simple API Call'}")
        print(f"Bedrock region: {BEDROCK_REGION}")
        print(f"Model ID: {BEDROCK_MODEL_ID}")
        print(f"Temperature: {TEMPERATURE}")
        print(f"Max tokens: {MAX_TOKENS}")
        
        print("\n✅ Configuration loaded successfully\n")
        return True
        
    except ImportError as e:
        print(f"❌ Configuration file error: {e}\n")
        return False


def check_image_directory():
    """Check image directory"""
    print("="*80)
    print("📁 Checking image directory...")
    print("="*80)
    
    image_dir = Path("../../data_output/Chem-X_Circularity_Guideline_v0.9-for-external-consultation/images")
    
    if not image_dir.exists():
        print(f"⚠️  Image directory does not exist: {image_dir}")
        print("    This doesn't affect functionality testing, but batch processing will fail\n")
        return False
    
    # Count images
    from PIL import Image
    images = []
    for ext in ['*.png', '*.jpg', '*.jpeg']:
        images.extend(image_dir.glob(ext))
    
    valid_images = 0
    for img_file in images:
        try:
            with Image.open(img_file) as img:
                if img.width >= 300 and img.height >= 300:
                    valid_images += 1
        except:
            pass
    
    print(f"Total images: {len(images)}")
    print(f"Valid images (>=300x300): {valid_images}")
    print(f"✅ Image directory OK\n")
    return True


def test_generator():
    """Test generator initialization"""
    print("="*80)
    print("🧪 Testing generator...")
    print("="*80)
    
    try:
        from api_mermaid_generator import BedrockMermaidGenerator
        
        print("Initializing generator...")
        generator = BedrockMermaidGenerator()
        
        print("\n✅ Generator initialization successful\n")
        return True
        
    except Exception as e:
        print(f"❌ Initialization failed: {e}\n")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run all tests"""
    print("\n")
    print("╔" + "="*78 + "╗")
    print("║" + " "*20 + "Bedrock Mermaid Generator Test" + " "*27 + "║")
    print("╚" + "="*78 + "╝")
    print("\n")
    
    results = []
    
    # Run all checks
    results.append(("Dependencies", check_imports()))
    results.append(("Configuration", check_config()))
    results.append(("AWS Credentials", check_aws_credentials()))
    results.append(("Image Directory", check_image_directory()))
    results.append(("Generator Initialization", test_generator()))
    results.append(("Bedrock Access", check_bedrock_access()))
    
    # Summary results
    print("="*80)
    print("📊 Test Summary")
    print("="*80)
    
    for name, passed in results:
        status = "✅ Passed" if passed else "❌ Failed"
        print(f"{name:.<30} {status}")
    
    passed_count = sum(1 for _, p in results if p)
    total_count = len(results)
    
    print(f"\nTotal: {passed_count}/{total_count} passed")
    
    if passed_count == total_count:
        print("\n🎉 All tests passed! Ready to run:")
        print("   python api_mermaid_generator.py")
    else:
        print("\n⚠️  Some tests failed, please fix based on the above information")
    
    print("\n")
    return passed_count == total_count


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
