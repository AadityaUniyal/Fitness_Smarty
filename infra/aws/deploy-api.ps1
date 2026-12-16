# Creates or updates the smarty-api stack. Run it yourself: it asks for the two secrets without showing them,
# and they go only to CloudFormation (as NoEcho parameters), never into a file or this repository.
#
#   .\infra\aws\deploy-api.ps1 -ImageTag d10a762
#
# Later updates that don't change the secrets can reuse them without anyone typing them again:
#   aws cloudformation deploy --region ap-southeast-1 --stack-name smarty-api --template-file infra/aws/api.yaml `
#     --capabilities CAPABILITY_IAM --parameter-overrides ImageTag=<tag>
param(
    [Parameter(Mandatory = $true)][string]$ImageTag,
    [string]$DebugForwarded = "1"
)
$ErrorActionPreference = "Stop"

function Read-Secret([string]$prompt) {
    $secure = Read-Host -Prompt $prompt -AsSecureString
    $plain = [System.Net.NetworkCredential]::new("", $secure).Password
    if (-not $plain) { throw "$prompt is empty" }
    return $plain
}

$databaseUrl = Read-Secret "DATABASE_URL (the Neon connection string Render uses)"
$jwtSecret = Read-Secret "JWT_SECRET (the same value as on Render, at least 32 characters)"
if ($jwtSecret.Length -lt 32) { throw "JWT_SECRET must be at least 32 characters" }

aws cloudformation deploy --region ap-southeast-1 --stack-name smarty-api `
    --template-file "$PSScriptRoot/api.yaml" --capabilities CAPABILITY_IAM --tags project=smarty `
    --parameter-overrides "ImageTag=$ImageTag" "DatabaseUrl=$databaseUrl" "JwtSecret=$jwtSecret" "DebugForwarded=$DebugForwarded"
Remove-Variable databaseUrl, jwtSecret

aws cloudformation describe-stacks --region ap-southeast-1 --stack-name smarty-api `
    --query "Stacks[0].Outputs[?OutputKey=='FunctionUrl'].OutputValue" --output text
