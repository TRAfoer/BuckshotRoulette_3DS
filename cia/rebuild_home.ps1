param([switch]$SkipProof)
# Regenerate the R35 HOME banner and icon against the existing R35 game.
$ErrorActionPreference = 'Stop'
function Invoke-HomeStep {
    param([string]$Program,[string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Failed $Program $Arguments" }
}
$oldTemp=$env:TEMP
$oldTmp=$env:TMP
Push-Location -LiteralPath $PSScriptRoot
try {
    $env:TEMP=$env:TMP=(Resolve-Path ../intermediate).Path
    Invoke-HomeStep python @('-B','impact_audio.py')
    foreach($name in 'audio.json','banner.wav'){
        Copy-Item -LiteralPath "work/impact_audio/$name" -Destination "out/$name" -Force
    }
    Invoke-HomeStep python @('-B','cwav.py')
    Invoke-HomeStep python @('-B','cwav.py','--verify-vgmstream')
    Invoke-HomeStep python @('-B','pose_source.py')
    Invoke-HomeStep python @('-B','banner.py')
    Invoke-HomeStep python @('-B','-c','import preview;preview.icon()')
    wsl.exe -d Ubuntu -e bash -c 'set -eu; cd ..; source env.sh; smdhtool --create "Buckshot Roulette R35" "Godot Camera + PICA200" "3DS Lab / Unofficial" cia/work/facing/icon.png cia/work/facing/wounded.smdh';if($LASTEXITCODE){throw 'icon failed'}
    foreach($file in 'pack.py','check_cgfx.py','preview.py'){
        Invoke-HomeStep python @('-B',$file)
    }
    $dump = "work/test-" + (Get-FileHash -LiteralPath ../build/BuckshotRoulette_R35.cia -Algorithm SHA256).Hash.Substring(0,12).ToLowerInvariant()
    New-Item -ItemType Directory -Force -Path $dump | Out-Null
    wsl.exe -d Ubuntu -e bash -c 'set -eu; source ../env.sh; exec "$CTR_SDK_ROOT/cia-tools/ctrtool" "$@"' bash -y "--exefsdir=$dump/exefs" "--romfsdir=$dump/romfs" "--exheader=$dump/header.bin" ../build/BuckshotRoulette_R35.cia *> "$dump/ctrtool.log"
    if ($LASTEXITCODE -ne 0) { throw "ctrtool failed. See $dump/ctrtool.log" }
    if((Get-FileHash "$dump/exefs/banner.bin").Hash -ne (Get-FileHash out/banner.bnr).Hash){ throw 'banner mismatch' }
    Invoke-HomeStep python @('-B','test_cxi.py')
    if (!$SkipProof) { Invoke-HomeStep python @('-B','proof.py') }
} finally {
    Pop-Location
    $env:TEMP=$oldTemp
    $env:TMP=$oldTmp
}
