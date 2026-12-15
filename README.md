# Buckshot Roulette · 3DS R35

> 非官方、非商业移植研究。仓库仅提供源码、脚本、配置与文档，不含原作资源包或可运行的游戏。贡献者保留其原创部分的所有权利。项目不声称获得原作授权，也不授予原作内容的再分发许可。
>
> Unofficial, noncommercial porting research. This repository provides source, scripts, configuration and documentation only. It includes no playable game or original asset pack. Contributors reserve all rights in their own work. This project grants no permission to redistribute the original content.

[权利声明 / Rights](LICENSE) · [免责声明 / Disclaimer](DISCLAIMER.md) · [第三方声明 / Third-party notices](THIRD_PARTY_NOTICES.md) · [本地资源 / Assets](ASSETS.md) · [构建 / Building](BUILDING.md)

## 共享工具链

本机的工具目录是 `C:\devkitPro\3ds`，WSL 路径为 `/mnt/c/devkitPro/3ds`。使用 PowerShell 的 `./rebuild.ps1` 或 `./cia/rebuild_home.ps1` 时会自动查找该目录。完整 SD 包和清单在 Windows Python 中生成。

- [env.sh](env.sh) 加载共享环境，并将临时文件定位到本工程的 `intermediate`。WSL 版 devkitARM、libctru、Citro3D、Picasso 及示例位于共享目录的 `wsl` 下。
- [engine.sh](engine.sh) 从共享目录的 `godot` 读取平台构建输入。首次链接会使用其中的 SDK 快照，命中缓存时使用共享编译器。平台补丁、相机接口与生成的链接缓存留在项目内。
- [workspace_paths.py](workspace_paths.py) 为 Windows 脚本定位 `godot` 中的许可、`cia-tools` 的打包程序和 `azahar` 的测试核心。工具清单在共享目录的 `checksums.json` 中。打包相机场景仍使用 `../NDS/vendor/godot4.1` 中的桌面版 Godot。
- 其他原生 3DS 项目可在自己的 WSL Bash 中执行 `source /mnt/c/devkitPro/3ds/env.sh` 后运行 `make`。共享目录的 README 记录了 SDK 使用方式。

## 源码与本地输入

此库在 `main` 分支维护 3DS 版。仓库根目录即构建目录，PowerShell 入口为 [rebuild.ps1](rebuild.ps1)。共用的 15 份 C 源码和头文件保存在 shared（`shared/nds_first_person_test`），切换 NDS 分支不会改变 3DS 编译使用的这份代码。修改共用逻辑时需核对两边的版本。

Git 仅跟踪移植代码、脚本、测试、配置与文档。以下路径均为本机输入，单独克隆仓库无法打出完整安装包。

- 本目录的 `build`、`romfs`、`intermediate`、`work`、`support`、`test/fixtures` 和 `cia` 下有生成数据、运行时资源或验证参考。请勿运行 `git clean -fdx`。
- 编译会读取 `../NDS/nds_first_person_test/build/local_text.h` 以及 `../NDS/nds_first_person_test/build/pure_3d/pure_props.inc` 和 `../NDS/nds_first_person_test/source_playable/play_audio_assets.h`。重新导出还要用同级 NDS 工程的工具、采样、NitroFS、`nds_single_player_assets`、`.work` 及 `vendor`。
- 原作输入在 `../Original/buckshot_pck_raw`，相机包从该目录读取两份原作脚本。保持三个目录同级。旧采集清单中的绝对路径由 [workspace_paths.py](workspace_paths.py) 在加载时转换。
- 下方提到的安装包、截图和测量报告只保存在本机。构建环境使用 Windows、Python、PowerShell 和 WSL Ubuntu，参考渲染使用 Godot 4.7，可用 `BUCKSHOT_GODOT_47` 指定本机程序。

CIA 试装包（`build/BuckshotRoulette_R35.cia`） · 3DSX 安装包（`build/BuckshotRoulette_R35_Old3DS_SD.zip`） · 同机位对比（`build/R35_round.png`） · 几何与提交量（`build/R35_stock_round.json`） · 双屏采集（`build/R35_stock_round_lcd.json`） · 包体核验（`build/R35_verify.json`）

## 放大镜和啤酒的圆形轮廓

桌面、拿起和使用时的完整镜框、啤酒罐身和罐口外沿都改成 28 等分。R34 的原始圆周有 14 段，部分简化档把不同圈的顶点合到一起，镜框左侧和罐口右边尤其明显。[模型生成](stock_round.py)按原圆心和半径重排各圈，在原有纹理分界内细分，保持罐身标签的位置。背面与内侧的部分圆环保留 14 段。斜看时仍会有透视缩短。

| 桌面外轮廓 | R34 最大半径误差 | R35 最大半径误差 |
| --- | ---: | ---: |
| 放大镜镜框 | 9.52% | 0.63% |
| 啤酒罐口 | 5.27% | 0.64% |
| 啤酒罐身 | 2.51% | 0.63% |

误差按打包后模型的圆周投影计算，取轮廓离原圆最远处的距离除以半径。桌面、近景和手持各批次均低于 0.65%。[资源打包](stock_detail.py)使玩家和庄家动作共用同一轮廓，保留各自的光照、开罐内壁、拉环、镜片、木柄和碎镜模型。根据更新后的顶点重新计算了剔除范围。RomFS 中只改动了 stock.bin，另外七件道具的两档模型逐材质比对一致。

左列 R34，右列 R35。依次为举起的放大镜、饮用时的罐口、下屏的两个道具（`build/R35_round.png`）

## 验证与性能

- 桌面档从 3,822 面到 4,098 面，近景档从 5,417 面到 5,677 面。含动作替换数据的 stock.bin 为 223,268 字节，复用原先的 223,680 字节区域，余 412 字节。没有增加运行时顶点缓冲。
- Azahar 初代 3DS 配置满档立体，满桌机位单帧三角面提交峰值从 60,092 到 61,538，增加 2.4%。绘制调用峰值从 430 到 432。最低线性内存余量 907,136 字节，与 R34 相同。尚未实测初代 3DS 帧率。
- 对照左右眼和下屏的 27 个固定姿态、135 帧取放和抬起，以及 135 帧使用动作。两件道具在满桌时也会出现在相邻物品的画面内。其余七件单独取放的 105 帧三个画面均逐像素一致。下屏 288 个深度样本通过检查。
- 3DSX 和 CIA 内的 CXI 已在模拟器启动并核对访存日志。模拟器主动退出时报告代码 16，游戏访存错误计数为零。真机安装和运行待测。

保留 work/r34-baseline 与 intermediate/r34、intermediate/r35 采集记录，可在本目录执行下列复验。

```powershell
python -B test/actors.py
python -B test/stock_subset.py
python -B test/stock_depth.py
python -B test/stock_round_check.py
python -B cia/proof.py
```

## 安装与操作

- CIA 使用 Title ID `000400000DB72300`，适用于支持自制软件的环境，无零售签名。
- SD 版将 ZIP 内的 `3ds` 文件夹合并到 SD 卡根目录，在 Homebrew Launcher 中启动。两版共用 `sdmc:/3ds/BuckshotRoulette/` 下的设置。
- 下屏可直接触摸物件和选项。使用方向键和 A 键也可选择。局内自动动作保留桌面，独立过场用黑底显示当前可交互的物件。入局时桌面从下方滑入。
- 简体中文双屏实录（`build/R35_zh.mp4`） · 普通模式（`build/R35_normal.mp4`） · 无尽模式（`build/R35_double.mp4`） · 语言选项（`build/R35_languages.png`）

## 语言与存档

在主菜单打开 **OPTIONS → LANGUAGE**（选项 → 语言），在下屏点选语言，或用方向键移动、A 确定、B 取消。更改会立即生效并自动保存。首次运行会读取 3DS 系统语言，无法匹配时用英文。继承旧版设置时初始为英文，音量、静音和已读教学保留。旧版不识别保存了非英文语言的记录，降级前可先切回英语并正常退出。

沿用原作 17 个语言选项与排序，包括简体中文、繁体中文、欧洲和拉美西班牙语、巴西和欧洲葡萄牙语。使用原项目的 93 项译文和 837 个扩展字形（`build/languages.json`），覆盖菜单、对白、吃药确认、道具、血量机、结算、重试与制作名单。签字纸、字母键盘、音量设备上的固定图案和标题美术保留原样。

## 下屏血量

[下屏血量条](lower_health.h)按 NDS 版布局固定在最下方 17 像素，庄家在左，玩家签名在右。借用上屏血量机的闪电和故障图案，跟随原有通电、扣血、恢复、最后一格闪烁与断线时序。局中自动动作和平移时血量留在原位，独立过场、暂停和血量机关闭时隐藏。底部不新增触控区域。自动动作时只要数值、图案、语言和姓名都不变，就复用已上传的透明图层。

玩家注射结束后，下屏沿桌面用 0.6 秒平滑移向庄家，固定俯视角和视野。第 0.7 秒显示原有选框、说明并开放触控。选定道具后先让它在对面抬起 0.4 秒，再用 0.4 秒移回玩家一侧。按 B 取消会直接用 0.6 秒滑回，保持原有的取消和库存规则。庄家自行使用道具时下屏保持玩家视角。

[下屏刷新逻辑](touch_plan.h)按触控内容、场景、焦点、姓名、光标和提示变化来刷新画面。固定画面沿用已提交的帧，淡入、滑动、局内自动动作和动态物件继续更新。

## 复活与结算

剧情重试保留本次运行的姓名、已读对白、当前大局和累计统计。双方恢复该局生命上限，重新发道具，清掉旧手铐和桌上状态。前两局回桌时庄家说 WELCOME BACK.，第三局重试时停顿。EXIT 按原作退出程序。新增的重试状态只在本次运行中保留。普通掉血继续使用桌边复苏。

[血量机](display_ui.h)按原作 HealthCounter.gd 使用 PLAYERWIN 的英文翻译和大写签名，按原作 DOTMATRI 字体的实际字宽排版。常规姓名、复苏对白和结算祝词均使用这次签名。选择目标的 YOU 保留原文。[字形比对](test/monitor_win.py)核对了 34 组输入的常规与获胜标签。

**复活**　按工程内 DeathManager、HealthCounter 和 MedicineManager 脚本统一[事件时序](revival.h)。普通受击约 0.08 秒后上屏遮黑，药物失血上屏立即遮黑，下屏持续显示桌面。遮黑后 0.4 秒播放放电声，再过 0.85 秒响起心跳、恢复视野并震动 0.3 秒。两片电击板保持 0.6 秒后按[原作轨迹](revival_assets.py)撤离。上屏使用原作回亮曲线，下屏在恢复后只保留 10% 的额外增亮。生命耗尽时跳过桌边复苏，进入上面的独立分支。原作低血量提醒移至计数器更新之后。

**连续行动与手铐**　[动作调度](game.h)从本次演出交接到下一次。庄家改用道具时先完成放回动作。补货前解除遗留手铐。双方上铐、检查、挣脱和受铐回桌按对应的动画选用原作声音。本版音效库共有 132 段。[会话测试](test/dealer_chain.c)覆盖 256 局，其中包含 385 次连续行动、101 次切换到道具。实录波形（`build/revival_sound.json`）对照 12 处原声。


## HOME 菜单

有声预览（`build/R35_HOME_preview.mp4`） · 透明动画（`build/R35_HOME.webp`） · 透明定帧（`build/R35_HOME.png`） · 深浅主题对照（`build/R35_themes.png`） · 小图标（`cia/work/facing/icon.png`）

选中游戏时保留受伤头部与原作电击蓄力声。离线预览在第 96 帧放电，约 1.6 秒。前景在 0.1 秒内推近，三颗原作子弹分别从两个深度展开，第 102 帧起左下角固定显示两行原作标题。背景保持透明，文字周围的深色边缘来自原字标的透明通道。

[姿势导出](cia/pose_source.py)提取工程原场景中第 21 帧的手和道具。[前景](cia/foreground.py)对近侧手的位置、比例和镜头做了构图调整，沿用源模型、UV 和材质，离线烘焙灯光，把可见表面转换到 HOME 的深度范围。[横幅](cia/banner.py)维持固定朝向，根骨骼和各层都使用 ScreenViewpoint，动画只做等比缩放。包内 CGFX 为 497,160 字节。

两眼离线试算（`build/R35_eyes.png`）用假定的左右眼位置检查遮挡。对 301 个时刻解码检查，标题出现后保持完整，距其他图层至少约 5 像素。真实播放速度、系统菜单的转向控制和左右眼效果需在真机核对。

## 真机计时

计时工具包（`build/R35_Performance_Kit.zip`）与游戏分发包分开。把工具包 SD 目录内的 3ds 文件夹合并到卡根目录，会增加空文件 `/3ds/BuckshotRoulette/perf.flag`。开启后暂存最近 16,384 帧。局内按 SELECT 暂停，再按 B 正常退出，程序在同一目录保存 `perf-*.csv`。删除空标记即可停用。在电脑上用 `python perf_stats.py 文件路径` 分界面汇总。

## 构建目录

- `support/` 保留 Godot 平台补丁、场景与相机数据。文件校验值（`support/checksums.json`）仅覆盖项目内的这些输入。
- `test/fixtures/` 是跨版本检查实际读取的输入。归档的视角、材质、录屏和可执行样本仅用来对照。构建产物需另行核实分发权限。
- `build/` 同时存放生成的头文件、当前检查结果和安装包。`romfs/` 为发布资源。`work/` 与 `intermediate/` 中的参考模型、原始采集和引擎构建输入仍用于重编和核验。
- 运行 `./rebuild.ps1` 重编，`./rebuild.ps1 -FromAssets` 同时重新导出资源。要生成完整的模拟器检查数据，使用 `./rebuild.ps1 -RunEmulator`。清理后未保留各轮实验的全部录像，单独运行需要录像的检查前应先采集相应模式。
- R35 保留了圆弧、道具遮挡和包体检查所需的基线。R29 与 R30 的历史性能比较、R33 与 R34 的整套旧版录制不随工程保留。

## 分步构建与采集

在本目录执行。下列操作会重建资源和测试录像。测试程序使用独立入口，正式安装包使用正常游戏流程。

```powershell
$env:TEMP=$env:TMP=(Resolve-Path intermediate).Path
python -B ui_mesh.py --tracks-only
python -B stock_detail.py
python -B draw_ranges.py
python -B pan_edges.py
python -B menu_restore.py
Copy-Item -LiteralPath intermediate/r28title/title.bin -Destination romfs/title.bin -Force
wsl.exe -d Ubuntu -e bash build.sh
python -B sd.py
python -B test/hybrid.py --assets-only
python -B test/self_camera.py
python -B test/rescue.py
python -B test/monitor_win.py
python -B test/boot.py title28 --sd --video
python -B test/opening.py
python -B test/boot.py normal --sd --video
python -B test/boot.py double --sd --video
python -B test/boot.py touch --sd --video
python -B test/boot.py waiver --sd --video
python -B test/boot.py panels --sd --video
python -B test/entry_controls.py
python -B test/panels.py
python -B test/boot.py entrance --sd --video
python -B test/kicks.py
python -B test/entrance.py
python -B test/boot.py campaign --sd
python -B test/boot.py marathon --sd
python -B test/residency.py
python -B test/stock_switch.py
python -B test/action_sound.py --compare-r22
foreach ($mode in 'normal','half','flat') { python -B test/stereo_boot.py $mode }
python -B test/signature_stereo.py
python -B test/signature_reveal.py
wsl.exe -d Ubuntu -e bash test/showcase.sh loss
Copy-Item -LiteralPath intermediate/showcase.3dsx -Destination intermediate/loss.3dsx -Force
python -B test/boot.py loss --video
python -B test/loss_lcd.py
python -B test/loss_sound.py
python -B test/stereo_boot.py loss
python -B test/loss_stereo.py
python -B test/heaven_particles.py
wsl.exe -d Ubuntu -e bash test/showcase.sh revival
python -B test/boot.py revival --video
python -B test/revival_lcd.py
python -B test/revival_sound.py
./cia/rebuild_home.ps1
```
