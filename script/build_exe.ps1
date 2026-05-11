param(
    [switch]$Windowed
)

$ErrorActionPreference = "Stop"
Set-Location -Path (Join-Path $PSScriptRoot "..")

Write-Host "[1/3] Sync dependencies with uv..."
uv sync --group dev --extra qr-decode

function Build-Exe {
    param(
        [string]$Name,
        [switch]$WithOcr
    )

    $pyinstallerArgs = @(
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name", $Name,
        "--collect-all", "textual",
        "--collect-all", "rich",
        "--collect-all", "PIL",
        "--collect-all", "qrcode",
        "--hidden-import", "PIL.PngImagePlugin",
        "--hidden-import", "textual.widgets.option_list",
        "tui.py"
    )

    if ($WithOcr) {
        $pyinstallerArgs += "--collect-all", "ddddocr"
        $pyinstallerArgs += "--collect-all", "onnxruntime"
        $pyinstallerArgs += "--hidden-import", "ddddocr"
        $pyinstallerArgs += "--hidden-import", "onnxruntime"
    }
    else {
        $pyinstallerArgs += "--exclude-module", "ddddocr"
        $pyinstallerArgs += "--exclude-module", "onnxruntime"
    }

    if ($Windowed) {
        $pyinstallerArgs = @("--windowed") + $pyinstallerArgs
    }
    else {
        $pyinstallerArgs = @("--console") + $pyinstallerArgs
    }

    Write-Host "Building $Name..."
    uv run pyinstaller @pyinstallerArgs
}

Write-Host "[2/3] Build exe with PyInstaller..."
Write-Host "请选择要打包的版本 (Please select the version to build):"
Write-Host "1. 图像识别版 (使用dddocer, larger size) -> yuketang-tui.exe"
Write-Host "2. 字位图识别版 (使用字位图, smaller size) -> yuketang-tui-lite.exe"
Write-Host "3. 全部打包 (Build both) -> [Default]"

$choice = Read-Host "请输入对应数字 (1/2/3)"

if ($choice -eq "1") {
    Build-Exe -Name "yuketang-tui" -WithOcr
    Write-Host "[3/3] Done. Output: dist\yuketang-tui.exe"
}
elseif ($choice -eq "2") {
    Build-Exe -Name "yuketang-tui-lite"
    Write-Host "[3/3] Done. Output: dist\yuketang-tui-lite.exe"
}
else {
    Build-Exe -Name "yuketang-tui" -WithOcr
    Build-Exe -Name "yuketang-tui-lite"
    Write-Host "[3/3] Done. Output: dist\yuketang-tui.exe and dist\yuketang-tui-lite.exe"
}
