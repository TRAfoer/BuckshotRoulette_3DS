$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
$prior = @($env:TMP,$env:TEMP,$env:APPDATA,$env:LOCALAPPDATA,$env:USERPROFILE,$env:HOME)
try {
    New-Item -ItemType Directory -Force -Path work/project/scripts,work/project/home,work/romfs | Out-Null
    $sandbox = (Resolve-Path work/project/home).Path
    $env:TMP = $env:TEMP = $env:APPDATA = $env:LOCALAPPDATA = $env:USERPROFILE = $env:HOME = $sandbox
    foreach ($file in 'project.godot','camera.gd','camera.tscn','global_script_class_cache.cfg') {
        Copy-Item -LiteralPath "project/$file" -Destination work/project
    }
    foreach ($script in 'CameraShaker.gd','CameraSocket.gd') {
        Copy-Item -LiteralPath "../Original/buckshot_pck_raw/scripts/$script" -Destination work/project/scripts
    }
    $godot = (Resolve-Path '../NDS/vendor/godot4.1/Godot_v4.1.1-stable_win64_console.exe').Path
    & $godot --headless --path work/project --script (Resolve-Path pack.gd).Path
    if ($LASTEXITCODE) {throw 'PCK generation failed'}
    & python -B normalize_pck.py
    if ($LASTEXITCODE) {throw 'PCK validation failed'}
    $package = (Resolve-Path work/romfs/Game.pck).Path
    $desktop = (Resolve-Path test/desktop.gd).Path
    # Test from an isolated directory, with no loose res:// files at the root.
    Push-Location -LiteralPath $sandbox
    try {
        $result = & $godot --headless --main-pack $package --fixed-fps 60 --script $desktop --quit-after 150
        $code = $LASTEXITCODE
        $result | Write-Output
        if ($code -or $result -notcontains 'R24 CAMERA CHECK PASSED') {throw 'Desktop camera test failed'}
    } finally {
        Pop-Location
    }
} finally {
    $env:TMP,$env:TEMP,$env:APPDATA,$env:LOCALAPPDATA,$env:USERPROFILE,$env:HOME = $prior
    Pop-Location
}
