# Nintendo 3DS 构建 / Building for Nintendo 3DS

## 中文

`main` 分支使用 Windows、PowerShell、Python 3、主机 GCC 和 WSL Ubuntu。请先核对[本地资源](ASSETS.md)。SDK 和原作内容均不随仓库提供，单独克隆无法完成构建。

共享工具默认位于 `C:\devkitPro\3ds`。WSL 使用 `/mnt/c/devkitPro/3ds/env.sh` 载入 devkitARM 和 3DS 库。工具目录还需包含 `godot` 的平台对象与许可、`cia-tools` 的打包工具和供模拟器测试使用的 `azahar` 核心。保存三个同级目录 `Original`、`NDS` 和 `3DS`。本地资源导出会使用桌面 Godot 4.1.1，部分参考渲染还需要 4.7。

以下命令从本仓库根目录的 PowerShell 运行。先导出共用的英文文本，再重编程序和 SD 包。输出会覆盖同名本地文件。仅在已有完整本机输入时运行。

```powershell
python -B ../NDS/nds_first_person_test/tools/export_local_text.py
./rebuild.ps1
python -B test/hybrid.py --assets-only
```

`./rebuild.ps1 -FromAssets` 同时重新导出资源。需要复验 HOME 包时，可在本地运行 `./cia/rebuild_home.ps1`。安装包和模拟器录像都需要独立的输入。新建的 SD 包使用当前 [NOTICE.txt](NOTICE.txt)，旧包仍含打包时的声明，不能用来核对新版声明。历史截图及本地报告链接只在相应文件存在时有效。

## English

The `main` branch uses Windows, PowerShell, Python 3, host GCC and WSL Ubuntu. See [ASSETS.md](ASSETS.md) for local inputs. A source checkout lacks the SDK, original content and prepared data needed for a complete build.

The shared tools default to `C:\devkitPro\3ds`. The build sources `/mnt/c/devkitPro/3ds/env.sh` in WSL for devkitARM and the 3DS libraries. Keep the platform objects and license files in `godot`, packagers in `cia-tools`, and the optional emulator core in `azahar`. The three sibling directories are `Original`, `NDS` and `3DS`. Asset export uses desktop Godot 4.1.1 and some reference renders require 4.7.

With the local inputs available, run the PowerShell block above from this repository's root. It prepares shared English text, rebuilds the program and SD archive, and checks the package. Existing output files may be replaced. Use `./rebuild.ps1 -FromAssets` to regenerate assets. HOME packaging uses `./cia/rebuild_home.ps1` and requires additional local inputs. Newly built SD archives contain the current [NOTICE.txt](NOTICE.txt). Older archives keep their original notice. Archived screenshots and reports are local only.

[使用范围 / Terms](LICENSE) · [声明 / Disclaimer](DISCLAIMER.md) · [依赖 / Dependencies](THIRD_PARTY_NOTICES.md)
