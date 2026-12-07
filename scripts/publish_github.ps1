param(
    [string]$Repo = "china-tower-elearning-assistant",
    [ValidateSet("private", "public")]
    [string]$Visibility = "private"
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw "GitHub CLI (gh) 未安装。请先安装 gh 并运行 gh auth login。"
}

gh auth status
if ($LASTEXITCODE -ne 0) { throw "GitHub CLI 未登录，请先运行 gh auth login" }

if (-not (Test-Path ".git")) {
    git init
    git add .
    git commit -m "chore: initial China Tower e-Learning Study Assistant 1.1.0"
    git branch -M main
}

gh repo create $Repo --$Visibility --source . --remote origin --push
Write-Host "Repository created: $Repo ($Visibility)"
