# Quick Lambda deployment script (PowerShell)
# Usage: .\scripts\deploy_lambda.ps1

$ErrorActionPreference = "Stop"

Write-Host "📦 Packaging Lambda function..." -ForegroundColor Cyan
Set-Location backend
Compress-Archive -Path lambda_function.py,rooms.py,trips.py,replan.py -DestinationPath lambda_deployment.zip -Force

Write-Host "🚀 Deploying to AWS Lambda (function: hello)..." -ForegroundColor Cyan
aws lambda update-function-code `
  --function-name hello `
  --zip-file fileb://lambda_deployment.zip `
  --region ap-southeast-2 | Out-Null

Write-Host "✅ Lambda deployed successfully!" -ForegroundColor Green
Write-Host "🧪 Test endpoint:" -ForegroundColor Yellow
Write-Host "   curl https://18nzkk6s01.execute-api.ap-southeast-2.amazonaws.com/default/config" -ForegroundColor White

Set-Location ..
