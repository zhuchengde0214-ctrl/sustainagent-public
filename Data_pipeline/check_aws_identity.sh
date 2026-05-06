#!/bin/bash
# Check AWS identity and permissions

# Use AWS CLI v2 (if available)
if [ -f /usr/local/bin/aws ]; then
    AWS_CMD=/usr/local/bin/aws
else
    AWS_CMD=aws
fi

echo "======================================"
echo "AWS identity and Bedrock Access Check"
echo "======================================"
echo "Using: $($AWS_CMD --version)"
echo ""

# 1. Check current identity
echo "1️⃣  Current AWS Identity:"
echo "--------------------------------------"
if $AWS_CMD sts get-caller-identity 2>/dev/null; then
    echo "✅ Authentication successful"
else
    echo "❌ Unable to retrieve identity information"
    echo "   Please configure AWS credentials first"
    echo ""
    echo "Configuration methods:"
    echo "  • Run: aws configure"
    echo "  • Or set environment variables: export AWS_ACCESS_KEY_ID=xxx"
    exit 1
fi

echo ""

# 2. If on EC2, show IAM role
echo "2️⃣  EC2 Instance Role (if on EC2):"
echo "--------------------------------------"
TOKEN=$(curl -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 21600" 2>/dev/null)
if [ ! -z "$TOKEN" ]; then
    ROLE_NAME=$(curl -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/iam/security-credentials/ 2>/dev/null)
    if [ ! -z "$ROLE_NAME" ]; then
        echo "✅ EC2 IAM Role: $ROLE_NAME"
        echo ""
        echo "Role details:"
        curl -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/iam/security-credentials/$ROLE_NAME 2>/dev/null | python3 -m json.tool
    else
        echo "⚠️  EC2 IAM Role not found"
    fi
else
    echo "⚠️  Not on an EC2 instance, or unable to access metadata service"
fi

echo ""

# 3. Check Bedrock Access
echo "3️⃣  Bedrock Access:"
echo "--------------------------------------"
REGION=$($AWS_CMD configure get region 2>/dev/null || echo "us-east-1")
if $AWS_CMD bedrock list-foundation-models --region "$REGION" 2>/dev/null | head -5 >/dev/null; then
    echo "✅ Have Bedrock access"
    echo ""
    echo "Available Claude models:"
    $AWS_CMD bedrock list-foundation-models --region "$REGION" 2>/dev/null | grep -A 2 "claude" | head -20
else
    echo "❌ No Bedrock access"
    echo ""
    echo "Required IAM permissions:"
    echo "  • bedrock:InvokeModel"
    echo "  • bedrock:ListFoundationModels"
    echo ""
    echo "Please contact your AWS administrator to add these permissions"
fi

echo ""
echo "======================================"
echo "Check complete"
echo "======================================"
