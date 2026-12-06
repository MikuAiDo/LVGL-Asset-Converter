$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    if (-not [Environment]::Is64BitProcess) {
        throw 'Use 64-bit PowerShell and Python to build the Windows x64 converter.'
    }
    npm.cmd ci --prefix tools/asset_converter/vendor
    if ($LASTEXITCODE) { throw 'npm ci failed.' }

    $nodeVersion = '24.14.0'
    $nodeHash = '63C259C81E5D472B5F11C8D506070130CB04A1ECF84B80377A34ED6EC9048088'
    $nodeFolder = New-Item -ItemType Directory -Force -Path build/asset-converter-node
    $nodeExe = Join-Path $nodeFolder.FullName 'node.exe'
    if (-not (Test-Path -LiteralPath $nodeExe) -or (Get-FileHash -LiteralPath $nodeExe).Hash -ne $nodeHash) {
        Invoke-WebRequest -UseBasicParsing "https://nodejs.org/dist/v$nodeVersion/win-x64/node.exe" -OutFile $nodeExe
        if ((Get-FileHash -LiteralPath $nodeExe).Hash -ne $nodeHash) {
            throw 'Node.js runtime checksum mismatch.'
        }
    }
    $nodeLicense = Join-Path $nodeFolder.FullName 'LICENSE.txt'
    if (-not (Test-Path -LiteralPath $nodeLicense)) {
        Invoke-WebRequest -UseBasicParsing "https://raw.githubusercontent.com/nodejs/node/v$nodeVersion/LICENSE" -OutFile $nodeLicense
    }

    python -m PyInstaller --noconfirm --workpath build/asset-converter-pyi packaging/lvgl_asset_converter.spec
    if ($LASTEXITCODE) { throw 'PyInstaller failed.' }
    Copy-Item -LiteralPath tools/asset_converter/README.md -Destination dist/LVGL_Asset_Converter/README.md
    python -m zipfile -c dist/LVGL_Asset_Converter.zip dist/LVGL_Asset_Converter
    if ($LASTEXITCODE) { throw 'Creating the portable zip failed.' }
}
finally {
    Pop-Location
}
