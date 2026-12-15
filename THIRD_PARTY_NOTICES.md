# Nintendo 3DS 第三方声明 / Third-party notices

## 适用范围 / Scope

本仓库提供非官方移植源码、构建脚本、测试和文档。仓库的权利声明只适用于贡献者有权许可的部分。下列组件、游戏内容和标识由各自权利人拥有，原有条款继续适用。项目不代表任何上游作者或平台方。

This unofficial port contains source code, build scripts, tests and documentation. The repository's rights statement covers only material the contributors may license. Each component, game asset and mark remains subject to its own terms. The project does not speak for its upstream authors or platform vendors.

### 原作与本地素材 / Original work and local assets

- [Buckshot Roulette](https://mikeklubnika.itch.io/buckshot-roulette) © 2023 Mike Klubnika. [CRITICAL REFLEX](https://www.criticalreflex.com/buckshot_roulette) 发行 / Publisher.
- [Godot 相机打包脚本 / Camera packaging](pack.ps1) 在本机读入原作脚本。模型、图像、音频、翻译、角色、界面与其他原作内容的权利归相应权利人。本项目不授予使用这些内容的许可，也不声称得到官方授权。
- Packaging reads original scripts locally. The rights to the game's models, images, sounds, translations, characters, interface and other creative content remain with their respective holders. This project grants no rights to that material and claims no official authorization.
- [字形生成 / Glyph generation](type_assets.py) 与 [本地化 / Localization](languages.py) 使用的字体包括 Steelfish、Fake Receipt、DOTMATRI、Averia Serif 和 Noto Sans 系列。请核实所用字体版本及其字形、嵌入和再分发条款。Check the actual font files and their terms for glyph generation, embedding and redistribution.
- Nintendo 和 Nintendo 3DS 等名称用于说明兼容平台。Nintendo and Nintendo 3DS are marks of Nintendo, used here to identify the target platform.

**未经相关权利人许可，请勿公开分发含原作内容的构建产物。** 这包括 ROMFS、PCK、生成资源、图标、横幅、3DSX、CIA 及 SD 压缩包。请使用自行合法取得且有权用于相应用途的输入。

**Do not publish builds containing the original work without permission from the relevant rights holders.** This includes ROMFS, PCK files, generated assets, icons, banners, 3DSX and CIA files, and SD archives. Use lawfully obtained inputs only for purposes for which you have permission.

## 运行时与链接库 / Runtime and link inputs

下表按 [链接脚本](engine.sh) 和本机用过的 SDK 版本清单记录。最终二进制包含的代码取决于构建配置及链接器选取的对象。各库的许可证仅适用于该组件。

The table follows the [link script](engine.sh) and the SDK package versions used for this port. Build options and the objects selected by the linker determine what is included in each binary. Each license applies to its own component.

| 组件 / Component | 署名与许可 / Attribution and license |
| --- | --- |
| [Godot Engine](https://godotengine.org/license/) · [SeleDreams / godot-4-3ds](https://github.com/SeleDreams/godot-4-3ds/tree/9ed3b74af7d741a8ce071e0f3ace3d07ca6c1636) | Godot contributors, Juan Linietsky, Ariel Manzur. 3DS 平台移植由 SeleDreams 等贡献者开发，本工程另有平台补丁。3DS port by SeleDreams and contributors, with local platform patches. MIT，原文见下 / full text below. |
| [libctru 2.7.0](https://github.com/devkitPro/libctru) · [Citro3D 1.7.1](https://github.com/devkitPro/citro3d) | devkitPro 与各库贡献者 / devkitPro and the respective contributors. zlib-style terms in the [libctru README](https://raw.githubusercontent.com/devkitPro/libctru/v2.7.0/README.md) and [Citro3D README](https://raw.githubusercontent.com/devkitPro/citro3d/v1.7.1/README.md). |
| [FreeType 2.14.1](https://freetype.org/license.html) | 本工程按 FreeType 许可（FTL）标注 / FreeType License (FTL). Portions of this software are copyright © 1996–2025 The FreeType Project (https://freetype.org). All rights reserved. |
| [bzip2 / libbzip2 1.0.8](https://sourceware.org/bzip2/) | Copyright © 1996–2019 Julian R Seward. All rights reserved. bzip2 license. |
| [libpng 1.6.53](https://github.com/pnggroup/libpng/blob/v1.6.53/LICENSE) | Copyright © 1995–2025 The PNG Reference Library Authors. PNG Reference Library License version 2. |
| [zlib 1.3.1](https://github.com/madler/zlib/blob/v1.3.1/LICENSE) | Copyright © 1995–2024 Jean-loup Gailly and Mark Adler. zlib license. |

本机共享工具目录下的 `sdk-info/versions.txt` 记录包版本。`wsl/portlibs/3ds/licenses/` 提供对应库的许可材料。另请核对工具链实际链接的 [GCC 运行库](https://www.gnu.org/licenses/gcc-exception-3.1.html)、[newlib](https://sourceware.org/newlib/COPYING.NEWLIB) 和 Godot 内置组件的逐项声明。

In the external SDK, see `sdk-info/versions.txt` for package versions and `wsl/portlibs/3ds/licenses/` for the supplied library terms. Check the applicable GCC runtime, newlib and bundled Godot component notices for the objects actually linked.

### Godot 许可原文 / Godot MIT license

以下原文仅适用于 Godot。The following text applies to Godot.

```text
Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md).
Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

[sd.py](sd.py) 在本地生成的 SD 压缩包中添加 `Godot-notices/`，内含该引擎版本的 `LICENSE.txt`、`COPYRIGHT.txt`、`AUTHORS.md` 和项目 [NOTICE.txt](NOTICE.txt)。[CIA 打包脚本](cia/pack.py) 没有自动附上这组文档。若已取得发布授权，请另行按实际交付形式提供完整的引擎及组件声明，并核对[官方指南](https://docs.godotengine.org/en/stable/about/complying_with_licenses.html)。

The local SD package includes Godot's license, component copyright notices and author list alongside the project notice under `Godot-notices/`. The CIA packaging step does not automatically include those documents. If distribution has been authorized, provide the complete applicable notices for that delivery format. See [Godot's guidance](https://docs.godotengine.org/en/stable/about/complying_with_licenses.html).

## 本地构建、打包和验证工具 / Local build, packaging and validation tools

下列工具在主机上使用，未作为工具包随源码提供。请查看所安装版本的许可文件。若另行分发工具、示例数据或工具产生的第三方内容，需单独核对适用条款。

These host tools are external dependencies. Consult the license files for each installed version. Check separate terms before redistributing tools, sample data or third-party material included in their output.

| 用途 / Role | 项目与署名 / Projects and credits |
| --- | --- |
| 编译与着色器 / Compilation and shaders | [devkitPro](https://devkitpro.org/) devkitARM r68 (GCC 16.1.0), [3dstools](https://github.com/devkitPro/3dstools) 1.3.1 (GPLv3 license text supplied), [Picasso](https://github.com/devkitPro/picasso) 2.7.2 (MIT, © 2014–2015 fincs), [SCons](https://scons.org/), desktop [Godot](https://godotengine.org/license/). |
| 应用封装与检查 / Packaging and inspection | [Project_CTR](https://github.com/3DSGuy/Project_CTR) makerom and ctrtool. [pycgfx](https://github.com/skyfloogle/pycgfx) © 2025 Floogle (MIT), [gltflib](https://github.com/sergkr/gltflib) © 2019 Sergey Krilov, © 2018 Luke Miller (MIT). |
| HOME 音频 / HOME audio | Jack Andersen, © 2015, DSP ADPCM encoder (`grok.c`, MIT, [cwavtool source](https://github.com/PabloMK7/cwavtool/tree/main/source/3ds/dspadpcm)). [vgmstream](https://github.com/vgmstream/vgmstream/releases/tag/r2168) r2168 for independent decoding checks. |
| 图像、数据与字体 / Images, data and fonts | [Python](https://www.python.org/), [Pillow](https://python-pillow.org/), [NumPy](https://numpy.org/), [SciPy](https://scipy.org/), [Numba](https://numba.pydata.org/), [OpenCV](https://opencv.org/), [fontTools](https://github.com/fonttools/fonttools). |
| 模拟与录制 / Emulation and capture | [Azahar](https://github.com/azahar-emu/azahar) libretro core, based on Citra. [FFmpeg / ffprobe](https://ffmpeg.org/legal.html) for capture and inspection. |

本机可在 `cia-tools/pycgfx-main/LICENSE`、`cia-tools/audio/LICENSE` 和 `wsl/licenses/` 查阅随工具提供的许可。The shared installation includes these tool notices and additional package-specific license files.
