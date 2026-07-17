$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $projectRoot

$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"
$mainSource = Get-Content -LiteralPath "main.py" -Raw -Encoding UTF8
$versionMatch = [regex]::Match(
    $mainSource,
    '(?m)^APP_VERSION\s*=\s*"([^"]+)"'
)
$namePrefixMatch = [regex]::Match(
    $mainSource,
    '(?m)^APP_NAME_PREFIX\s*=\s*"([^"]+)"'
)
if (-not $versionMatch.Success -or -not $namePrefixMatch.Success) {
    throw "无法从 main.py 读取 APP_VERSION 或 APP_NAME_PREFIX。"
}
$appName = "{0}-{1}" -f $namePrefixMatch.Groups[1].Value, $versionMatch.Groups[1].Value

$iconPath = Join-Path $projectRoot "assets\app_icon.ico"
if (-not (Test-Path $iconPath)) {
    throw "未找到应用图标: $iconPath"
}

$iconDataArgument = "$iconPath;assets"
$entryPoint = "main.py"
$commonArguments = @(
    "--noconsole",
    "--onefile",
    "--name", $appName,
    "--icon", $iconPath,
    "--add-data", $iconDataArgument,
    "--clean",
    "--collect-submodules", "bleak",
    "--collect-submodules", "winrt"
)

if (Test-Path $venvPython) {
    & $venvPython -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('PyInstaller') else 1)"
    if ($LASTEXITCODE -eq 0) {
        & $venvPython -m PyInstaller @commonArguments $entryPoint
        exit $LASTEXITCODE
    }
}

Write-Host "PyInstaller 没有安装在项目 .venv 中，使用兼容模式打包..." -ForegroundColor Yellow
Write-Host "更稳的做法是先执行: .\.venv\Scripts\python.exe -m pip install pyinstaller" -ForegroundColor Yellow

& pyinstaller @commonArguments `
    --paths ".venv\Lib\site-packages" `
    --hidden-import "PySide6.QtCore" `
    --hidden-import "PySide6.QtGui" `
    --hidden-import "PySide6.QtWidgets" `
    $entryPoint
exit $LASTEXITCODE
