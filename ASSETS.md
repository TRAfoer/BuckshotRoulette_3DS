# 本地资源与提交范围 / Local assets and repository scope

## 中文

仓库只收录移植源码、构建脚本、测试、必要配置和说明。请从[作者页面](https://mikeklubnika.itch.io/buckshot-roulette)或[官方商店](https://store.steampowered.com/app/2835570/Buckshot_Roulette/)合法取得原作，并先确认许可范围。本项目不提供原作资源下载或转授权。

开发目录采用同级布局，只有当前平台的代码属于这个仓库。

| 位置 | 本机用途 |
| --- | --- |
| `../Original` | 原始输入与本地清单，包括 `buckshot_pck_raw`、Godot 导入和导出数据以及主场景 |
| `build`、`romfs`、`work`、`intermediate`、`support` | 生成头文件、模型、声音、贴图、相机包、引擎缓存与参考输入 |
| `../NDS` | 共用的本地素材、导出工具和桌面版 Godot |
| `cia/out`、`cia/work`、`build` | 横幅、图标、音频及安装包。`.3dsx`、`.cia`、SD 压缩包与 PCK 都可能含原作内容 |
| `../NDS/nds_first_person_test/build/local_text.h` | 从本地英文翻译资源生成的对白、提示和结算文字，仅用于本机编译 |

提交前用 `git status --short` 和 `git diff --cached --name-only` 检查范围。白名单仍需要人工复核，尤其注意源码里的内嵌数据、文案、个人路径及测试记录。不要强制加入游戏文件、生成的头文件、工具链、安装包、截图、录像、存档或个人配置。忽略列表只影响 Git 的默认选取，无法过滤手工制作的压缩包、网页上传或既有历史。

本地输出可能含受保护的内容。没有相应权利或授权时，请勿发布这些文件，也不要把整个开发目录作为附件分享。部分被忽略的数据是不可缺少的构建输入，备份时请将其与可分享的源码分开保管。

## English

This repository contains port code, build scripts, tests, selected configuration and documentation. Obtain the game lawfully from the [author](https://mikeklubnika.itch.io/buckshot-roulette) or [official store](https://store.steampowered.com/app/2835570/Buckshot_Roulette/), and verify your rights before using its content. This project supplies no original asset downloads or sublicenses.

The development layout uses sibling directories. Only this platform's source tree belongs to this repository.

| Location | Local use |
| --- | --- |
| `../Original` | Source inputs and manifests, including `buckshot_pck_raw`, Godot imports and exports, and the main scene |
| `build`, `romfs`, `work`, `intermediate`, `support` | Generated headers, models, audio, textures, camera package, engine cache and reference inputs |
| `../NDS` | Local shared assets, exporters and desktop Godot |
| `cia/out`, `cia/work`, `build` | Banners, icons, audio and installers. `.3dsx`, `.cia`, SD archives and PCK files can contain original material |
| `../NDS/nds_first_person_test/build/local_text.h` | Dialogue, prompts and results text generated locally from the English translation resources |

Review `git status --short` and `git diff --cached --name-only` before committing. Check even allowed source files for embedded content, copied text, personal paths and test records. Keep game files, generated headers, toolchains, packages, screenshots, recordings, saves and personal settings out of Git. Ignore rules do not filter manual archives, browser uploads or existing history.

Local outputs can contain protected works. Do not publish them without the necessary rights or permissions. Do not share the whole development folder. Several ignored files are essential build inputs. Keep private backups separate from any source intended for sharing.

[构建 / Building](BUILDING.md) · [权利声明 / Rights notice](LICENSE) · [第三方声明 / Third-party notices](THIRD_PARTY_NOTICES.md)
