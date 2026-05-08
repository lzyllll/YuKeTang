param(
    [switch]$Windowed
)

$ErrorActionPreference = "Stop"
Set-Location -Path (Join-Path $PSScriptRoot "..")

Write-Host "[1/3] Sync dependencies with uv..."
uv sync --group dev --extra qr-decode

$pyinstallerArgs = @(
    "--noconfirm",
    "--clean",
    "--onefile",
    "--name", "yuketang-tui",
    "--collect-all", "textual",
    "--collect-all", "rich",
    "--collect-all", "PIL",
    "--collect-all", "qrcode",
    "--collect-all", "ddddocr",
    "--collect-all", "onnxruntime",
    "--hidden-import", "PIL.PngImagePlugin",
    "--hidden-import", "textual.widgets.option_list",
    "--hidden-import", "ddddocr",
    "--hidden-import", "onnxruntime",
    "tui.py"
)

if ($Windowed) {
    $pyinstallerArgs = @("--windowed") + $pyinstallerArgs
}
else {
    $pyinstallerArgs = @("--console") + $pyinstallerArgs
}

Write-Host "[2/3] Build exe with PyInstaller..."
uv run pyinstaller @pyinstallerArgs

Write-Host "[3/3] Done. Output: dist\\yuketang-tui.exe"
