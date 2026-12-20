#!/bin/bash
# Quick Lambda deployment script
# Usage: ./scripts/deploy_lambda.sh

set -e

echo "📦 Packaging Lambda function..."
cd backend
zip -q lambda_deployment.zip lambda_function.py rooms.py trips.py replan.py

echo "🚀 Deploying to AWS Lambda (function: hello)..."
aws lambda update-function-code \
  --function-name hello \
  --zip-file fileb://lambda_deployment.zip \
  --region ap-southeast-2

echo "✅ Lambda deployed successfully!"
echo "🧪 Test endpoint:"
echo "   curl https://18nzkk6s01.execute-api.ap-southeast-2.amazonaws.com/default/config"

cd ..
