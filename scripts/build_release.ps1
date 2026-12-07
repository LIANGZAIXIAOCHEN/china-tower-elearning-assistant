$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $root

$buildRootBase = $env:COURSE_ASSISTANT_BUILD
if (-not $buildRootBase) {
    if (Test-Path 'D:\') {
        $buildRootBase = 'D:\CourseAssistantBuild'
    } else {
        $buildRootBase = Join-Path $root 'build\release'
    }
}
$runId = Get-Date -Format 'yyyyMMdd-HHmmss'
$buildRoot = Join-Path $buildRootBase ("run-" + $runId)
$appOut = Join-Path $buildRoot 'app'
$work = Join-Path $buildRoot 'work'
$spec = Join-Path $buildRoot 'spec'
$artifacts = Join-Path $buildRoot 'artifacts'
$artifactsFinal = Join-Path $buildRootBase 'artifacts'

New-Item -ItemType Directory -Force -Path $buildRoot, $appOut, $work, $spec, $artifacts, $artifactsFinal | Out-Null

$version = (& python -c "from course_assistant import __version__; print(__version__)").Trim()
if (-not $version) { throw 'Cannot read version' }
Write-Host "Building CourseAssistant $version"
Write-Host "Build root: $buildRoot"

& python scripts/build_icon.py
if ($LASTEXITCODE -ne 0) { throw 'icon build failed' }

& python -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) { throw 'tests failed' }

$pyinstallerArgs = @(
    '--noconfirm',
    '--clean',
    '--windowed',
    '--name', 'CourseAssistant',
    '--icon', (Join-Path $root 'assets\icon\app.ico'),
    '--add-data', ((Join-Path $root 'course_assistant\web') + ';course_assistant/web'),
    '--add-data', ((Join-Path $root 'config.example.json') + ';.'),
    '--add-data', ((Join-Path $root 'LICENSE') + ';.'),
    '--add-data', ((Join-Path $root 'NOTICE') + ';.'),
    '--add-data', ((Join-Path $root 'THIRD_PARTY_NOTICES.md') + ';.'),
    '--collect-all', 'playwright',
    '--hidden-import', 'playwright.sync_api',
    '--distpath', $appOut,
    '--workpath', $work,
    '--specpath', $spec,
    (Join-Path $root 'run_app.py')
)
& pyinstaller @pyinstallerArgs
if ($LASTEXITCODE -ne 0) { throw 'app build failed' }

$appDir = Join-Path $appOut 'CourseAssistant'
Copy-Item -LiteralPath (Join-Path $root 'README.md') -Destination $appDir -Force
Copy-Item -LiteralPath (Join-Path $root 'LICENSE') -Destination $appDir -Force
Copy-Item -LiteralPath (Join-Path $root 'NOTICE') -Destination $appDir -Force
Copy-Item -LiteralPath (Join-Path $root 'THIRD_PARTY_NOTICES.md') -Destination $appDir -Force
Copy-Item -LiteralPath (Join-Path $root 'COMPLIANCE.md') -Destination $appDir -Force
Copy-Item -LiteralPath (Join-Path $root 'docs') -Destination $appDir -Recurse -Force

$portable = Join-Path $artifacts "ChinaTowerELearningAssistant-Portable-$version-win-x64.zip"
if (Test-Path $portable) { Remove-Item -LiteralPath $portable -Force }
Compress-Archive -Path (Join-Path $appDir '*') -DestinationPath $portable -CompressionLevel Optimal

$payload = Join-Path $buildRoot 'payload.zip'
if (Test-Path $payload) { Remove-Item -LiteralPath $payload -Force }
Compress-Archive -Path (Join-Path $appDir '*') -DestinationPath $payload -CompressionLevel Optimal

$setupArgs = @(
    '--noconfirm',
    '--clean',
    '--onefile',
    '--windowed',
    '--name', 'ChinaTowerELearningAssistant-Setup',
    '--icon', (Join-Path $root 'assets\icon\app.ico'),
    '--add-data', ($payload + ';.'),
    '--add-data', ((Join-Path $root 'assets\icon\app.ico') + ';.'),
    '--distpath', $artifacts,
    '--workpath', (Join-Path $work 'installer'),
    '--specpath', $spec,
    (Join-Path $root 'installer\setup.py')
)
& pyinstaller @setupArgs
if ($LASTEXITCODE -ne 0) { throw 'installer build failed' }

$setup = Join-Path $artifacts 'ChinaTowerELearningAssistant-Setup.exe'
$versionedSetup = Join-Path $artifacts "ChinaTowerELearningAssistant-Setup-$version-win-x64.exe"
Move-Item -LiteralPath $setup -Destination $versionedSetup -Force

Get-ChildItem -LiteralPath $artifacts -File | Where-Object { $_.Name -ne 'SHA256SUMS.txt' } | ForEach-Object {
    $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  $($_.Name)"
} | Set-Content -LiteralPath (Join-Path $artifacts 'SHA256SUMS.txt') -Encoding ASCII

Copy-Item -Path (Join-Path $artifacts '*') -Destination $artifactsFinal -Force

Write-Host ''
Write-Host 'Artifacts:'
Get-ChildItem -LiteralPath $artifactsFinal -File | Where-Object { $_.Name -match 'CourseAssistant|SHA256' } | ForEach-Object { Write-Host "  $($_.FullName)  $([math]::Round($_.Length / 1MB, 1)) MB" }
