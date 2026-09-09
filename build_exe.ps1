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

$startupVideoShortPath = Join-Path $projectRoot "assets\startup_animation_short.mp4"
$startupVideoFullPath = Join-Path $projectRoot "assets\startup_animation_full.mp4"
if (-not (Test-Path $startupVideoShortPath)) {
    throw "未找到 0.5 秒启动动画: $startupVideoShortPath"
}
if (-not (Test-Path $startupVideoFullPath)) {
    throw "未找到 5 秒启动动画: $startupVideoFullPath"
}

$iconDataArgument = "assets\app_icon.ico;assets"
$startupVideoShortDataArgument = "assets\startup_animation_short.mp4;assets"
$startupVideoFullDataArgument = "assets\startup_animation_full.mp4;assets"
$entryPoint = "main.py"
$commonArguments = @(
    "--noconsole",
    "--onefile",
    "--name", $appName,
    "--icon", "assets\app_icon.ico",
    "--add-data", $iconDataArgument,
    "--add-data", $startupVideoShortDataArgument,
    "--add-data", $startupVideoFullDataArgument,
    "--clean",
    "--collect-submodules", "bleak",
    "--collect-submodules", "winrt"
)

if (Test-Path $venvPython) {
    $previousErrorActionPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $venvPython -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('PyInstaller') else 1)" *> $null
    $venvHasPyInstaller = $LASTEXITCODE -eq 0
    $ErrorActionPreference = $previousErrorActionPreference
    if ($venvHasPyInstaller) {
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
    --hidden-import "PySide6.QtMultimedia" `
    --hidden-import "PySide6.QtMultimediaWidgets" `
    $entryPoint
exit $LASTEXITCODE
