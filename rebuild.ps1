param([switch]$FromAssets,[switch]$RunEmulator,[switch]$VerifyOnly)
$ErrorActionPreference='Stop'
function Invoke-GameCheck {
    param([string]$Command,[string[]]$Parameters)
    & $Command @Parameters
    if($LASTEXITCODE -ne 0){throw "Command failed $Command $Parameters"}
}
$previousTemp=$env:TEMP
$previousTmp=$env:TMP
Push-Location -LiteralPath $PSScriptRoot
try {
    New-Item -ItemType Directory -Force -Path build,intermediate,romfs | Out-Null
    $env:TEMP=$env:TMP=(Resolve-Path intermediate).Path
    $nds='shared/nds_first_person_test'
    $textTool = '../NDS/nds_first_person_test/tools/export_local_text.py'
    if ($FromAssets -or !(Test-Path -LiteralPath '../NDS/nds_first_person_test/build/local_text.h')) {
        Invoke-GameCheck python @('-B', $textTool)
    }
    & ./compile_host.ps1
    if($FromAssets){
        foreach($script in 'type_assets.py','menu_assets.py','languages.py','credits_lang.py','ending_assets.py','entry_assets.py','kickoff.py','bottle_track.py','media.py','items.py','material_bake.py','performance.py','stock_detail.py','color_reference.py','item_light.py','keyframes.py','sample.py','godot_reference.py','bake.py','route.py','banks.py','rescue.py','heaven.py','heaven_dust.py','smoker.py','ui_mesh.py','entry_mesh.py','car_reference.py','car_light.py','street.py','backdrop.py','lamp_reference.py','lamps.py','arrival_reference.py','arrival_light.py','blink.py','head_light.py','tempo.py','finish_layer.py','draw_ranges.py','pan_edges.py','revival_assets.py'){
            Invoke-GameCheck python @('-B','-u',$script)
            if($script -eq 'arrival_reference.py'){Invoke-GameCheck python @('-B','-u',$script,'--recovery')}
        }
    }
    Invoke-GameCheck python @('-B','test/stock_action_depth.py')
    foreach($test in 'flow','donor','lower_health','monitor_locales','heaven_locales','ending_locales','touch','sound','camera','acting','profile','director','lighting','item_light','signature','tempo','stereo','performance_log','frame_clock','face_response','dealer_chain','revival','loss'){
        Invoke-GameCheck gcc @('-std=c11','-O2','-I.','-Ibuild',"-I$nds/source_playable",'-Wall','-Wextra','-Werror',"test/$test.c","$nds/source_playable/play_session.c","$nds/source_items_v15/gameplay_core.c",'-o',"build/$test.exe")
        Invoke-GameCheck "./build/$test.exe" @()
    }
    Invoke-GameCheck python @('-B','test/rescue.py')
    Invoke-GameCheck python @('-B','test/monitor_win.py')
    Invoke-GameCheck python @('-B','test/language_layout.py')
    Invoke-GameCheck python @('-B','test/entry_controls.py')
    Invoke-GameCheck python @('-B','test/main_light_inventory.py')
    Invoke-GameCheck python @('-B','test/other_light_inventory.py')
    Invoke-GameCheck python @('-B','test/cameras.py')
    Invoke-GameCheck python @('-B','test/grade.py')
    if(!$VerifyOnly){
        Invoke-GameCheck python @('-B','menu_restore.py')
        Copy-Item -LiteralPath intermediate/r28title/title.bin -Destination romfs/title.bin -Force
        & ./pack.ps1
        Invoke-GameCheck python @('-B','-c',"from PIL import Image; Image.open('../NDS/nds_first_person_test/assets/branding/icon.png').convert('RGB').resize((48,48),Image.Resampling.NEAREST).save('build/icon.png')")
        Invoke-GameCheck wsl.exe @('-d','Ubuntu','-e','bash','build.sh')
        Invoke-GameCheck python @('-B','sd.py')
    }
    Invoke-GameCheck python @('-B','test/shader_check.py')
    Invoke-GameCheck python @('-B','test/actors.py')
    Invoke-GameCheck python @('-B','test/stock_depth.py')
    Invoke-GameCheck python @('-B','test/materials.py')
    if($FromAssets -or $VerifyOnly -or $RunEmulator){
        Invoke-GameCheck python @('-B','-u','test/visibility.py')
        Invoke-GameCheck python @('-B','-u','test/animated.py')
    }
    if($RunEmulator){
        foreach($mode in 'lab','labnew','livecam','joined','normal','reread','hold','double','touch','langcn','langboot','langall','title28','panels','waiver','entrance','club','options','restore','upgrade','replay','campaign','marathon'){
            $opts=@('-B','-u','test/boot.py',$mode,'--sd')
            if($mode -notin 'restore','upgrade','campaign','marathon'){$opts+='--video'}
            Invoke-GameCheck python (@('-B','-c','import sys,subprocess;subprocess.run([sys.executable]+sys.argv[1:],timeout=360,check=True)') + $opts)
        }
        Invoke-GameCheck python @('-B','test/language_lcd.py')
        Invoke-GameCheck python @('-B','-u','test/boot.py','nodsp','--sd','--silent')
        Invoke-GameCheck wsl.exe @('-d','Ubuntu','-e','bash','test/stereo.sh')
        foreach($mode in 'normal','half','flat','double','live','new','stress','single','preview'){
            Invoke-GameCheck python @('-B','-u','test/stereo_boot.py',$mode)
        }
        Invoke-GameCheck wsl.exe @('-d','Ubuntu','-e','bash','test/showcase.sh','donor')
        Invoke-GameCheck python @('-B','-u','test/boot.py','donor','--video')
        Invoke-GameCheck python @('-B','-u','test/stereo_boot.py','donor')
        Invoke-GameCheck python @('-B','test/donor_lcd.py')
        Invoke-GameCheck wsl.exe @('-d','Ubuntu','-e','bash','test/showcase.sh')
        Invoke-GameCheck python @('-B','-u','test/boot.py','showcase','--video')
        Invoke-GameCheck python @('-B','-u','test/boot.py','tempo','--video')
        Invoke-GameCheck wsl.exe @('-d','Ubuntu','-e','bash','test/showcase.sh','loss')
        Copy-Item -LiteralPath intermediate/showcase.3dsx -Destination intermediate/loss.3dsx -Force
        Invoke-GameCheck python @('-B','-u','test/boot.py','loss','--video')
        Invoke-GameCheck python @('-B','test/loss_lcd.py')
        Invoke-GameCheck python @('-B','test/loss_sound.py')
        Invoke-GameCheck python @('-B','-u','test/stereo_boot.py','loss')
        Invoke-GameCheck python @('-B','test/loss_stereo.py')
        Invoke-GameCheck python @('-B','test/heaven_particles.py')
        Invoke-GameCheck wsl.exe @('-d','Ubuntu','-e','bash','test/showcase.sh','revival')
        Invoke-GameCheck python @('-B','-u','test/boot.py','revival','--video')
        Invoke-GameCheck python @('-B','test/revival_lcd.py')
        Invoke-GameCheck python @('-B','test/revival_sound.py')
        Invoke-GameCheck python @('-B','test/action_sound.py','--compare-r22')
        Invoke-GameCheck python @('-B','test/depth_samples.py','--screens')
        Invoke-GameCheck python @('-B','test/motion_clips.py')
        Invoke-GameCheck python @('-B','test/clip.py')
        Invoke-GameCheck python @('-B','test/preview.py')
        Invoke-GameCheck python @('-B','test/preview.py','--table')
        Invoke-GameCheck python @('-B','test/preview.py','--slide')
    }
    if($RunEmulator -or $VerifyOnly){
        Invoke-GameCheck python @('-B','test/opening.py')
        Invoke-GameCheck python @('-B','test/panels.py')
        Invoke-GameCheck python @('-B','test/camera_lab.py')
        Invoke-GameCheck python @('-B','test/residency.py')
        Invoke-GameCheck python @('-B','test/wells.py','--capture')
        Invoke-GameCheck python @('-B','test/stock_switch.py')
        Invoke-GameCheck python @('-B','test/shared_view.py')
        Invoke-GameCheck python @('-B','test/audio_capture.py','--compare-r21')
        Invoke-GameCheck python @('-B','test/pacing.py')
        Invoke-GameCheck python @('-B','test/table.py')
        Invoke-GameCheck python @('-B','test/rounds.py')
        Invoke-GameCheck python @('-B','test/details.py')
        Invoke-GameCheck python @('-B','test/late.py')
        Invoke-GameCheck python @('-B','test/eye_cull.py')
        Invoke-GameCheck python @('-B','test/hybrid.py')
        Invoke-GameCheck python @('-B','test/kicks.py')
        Invoke-GameCheck python @('-B','test/entrance.py')
        Invoke-GameCheck python @('-B','test/arrival.py')
        Invoke-GameCheck python @('-B','test/recovery.py')
        Invoke-GameCheck python @('-B','test/other_light_inventory.py','--screens')
        Invoke-GameCheck python @('-B','test/street.py')
        Invoke-GameCheck python @('-B','test/light_capture.py')
        Invoke-GameCheck python @('-B','test/light_events.py')
        Invoke-GameCheck python @('-B','test/surface_colors.py')
        Invoke-GameCheck python @('-B','test/blink_capture.py','--normal')
        Invoke-GameCheck python @('-B','test/tempo_capture.py')
        Invoke-GameCheck python @('-B','test/tempo_sound.py')
        Invoke-GameCheck python @('-B','test/compare_recovery.py')
        Invoke-GameCheck python @('-B','test/compare_arrival.py')
        Invoke-GameCheck python @('-B','test/signature_stereo.py')
        Invoke-GameCheck python @('-B','test/stereo_capture.py')
        Invoke-GameCheck python @('-B','test/balance.py')
        Invoke-GameCheck python @('-B','test/final.py')
        Invoke-GameCheck python @('-B','test/abort_regression.py')
        Invoke-GameCheck python @('-B','test/original_ui.py')
    }
} finally {
    $env:TEMP=$previousTemp
    $env:TMP=$previousTmp
    Pop-Location
}
