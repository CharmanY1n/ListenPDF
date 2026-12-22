param(
    [string]$Python = ".\.venv\Scripts\python.exe",
    [ValidateSet("x86_64-pc-windows-msvc", "x86_64-pc-windows-gnu")]
    [string]$Target = "x86_64-pc-windows-msvc",
    [switch]$EngineOnly
)

$ErrorActionPreference = "Stop"
$source = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $source
try {
    $pythonPath = (Resolve-Path -LiteralPath $Python).Path
    $engineArgs = @(
        "--noconfirm", "--onedir", "--console", "--name", "listenpdf-engine",
        "--paths", ".", "--distpath", "src-tauri/binaries", "--workpath", ".tools/pyinstaller",
        "--specpath", ".tools", "--collect-data", "imageio_ffmpeg", "--collect-data", "kokoro_onnx",
        "--hidden-import", "win32timezone",
        "--collect-all", "espeakng_loader",
        "--copy-metadata", "edge-tts", "--copy-metadata", "kokoro-onnx",
        "--recursive-copy-metadata", "phonemizer", "backend/main.py"
    )
    New-Item -ItemType Directory -Force .tools | Out-Null
    & $pythonPath -m PyInstaller @engineArgs
    if ($LASTEXITCODE) { throw "PyInstaller exited with code $LASTEXITCODE." }
    if (!$EngineOnly) {
        $nativeTarget = ((rustc -vV | Select-String "^host: ").Line -replace "^host: ", "")
        $targetArgs = if ($nativeTarget -ne $Target) { @("--target", $Target) } else { @() }
        npm.cmd run tauri -- build @targetArgs --config src-tauri/tauri.bundle.conf.json --ci
        if ($LASTEXITCODE) { throw "Tauri bundling exited with code $LASTEXITCODE." }
    }
} finally {
    Pop-Location
}
