# Han Grid

我是 CJK 字体用户，主要用 CJ 两种语言，同时略有一点强迫症和完美主义。但是即使我再怎么找，也很难找到有正好完美符合下列需求的字体。此前断断续续地研究了很久字体制作，但因为影响字体观感的参数过多，调试需要耗费大量精力，因此并未觅得良方。最近萌生了利用 AI 协助重新尝试的想法，因此催生了此项目。最终消耗了约两周 GPT Pro 额度的用量，完成了我心中完美字体的制作。

我心中的完美字体:

+ 支持尽量多的 CJK 字符，包含两种繁体字形
+ 严格的等宽设定，2 个半角英数字符刚好等于 1 个 CJK 全角字符，而且能被操作系统正确识别为 `等宽字体` 以兼容部分只能使用等宽字体的软件
+ 有好看的终端模拟器显示效果(绝不混淆编码人员友好的英数字符设计，以及加入 Nerd Fonts 图标)

我曾尝试过使用 [Source Han Mono / 思源等宽](https://github.com/adobe-fonts/source-han-mono)，它结合了 [Source Code Pro](https://github.com/adobe-fonts/source-code-pro/) 和 [Source Han Sans / 思源黑体](https://github.com/adobe-fonts/source-han-sans/)，这两个字体都是我喜欢的字体，它也基本上满足了前 2 点要求。

但它有一个致命的问题，虽然它名字里面带有 `Mono / 等宽`，但实际上元数据设置有问题，导致其无法被操作系统正确地识别为等宽字体，因此一些软件中根本无法选择使用；其次，它的 CJK 字形版本已经 7 年没更新过了(对于本项目发布的时间 2026-11-25 来说)！因此它存在着无法忽视的巨大问题。

我也曾尝试使用 [Sarasa Gothic / 更纱黑体](https://github.com/be5invis/Sarasa-Gothic)。这是最贴近我上面三条要求的字体，但是它也有很明显的缺点，满足我前 2 点要求的字体的文件体积实在是太大了(超过 500M)，这很难让人接受，而且它并不满足第 3 点要求。

## 项目简述

Han Grid 是构建 Han Grid Mono 的 Python 命令行工具。它将 Source Han Sans 的新版 CJK 字形和地区排版与 Source Han Mono 的西文及斜体结合，面向终端提供单格 500、双格 1000 的字宽和系统等宽标记。每个字符的宽度按 Unicode 东亚宽度属性确定，与终端计算的列数一致：CJK 文字和全角符号占两格，半角英数占一格。组合附标与基字共用一格。

工具支持 CJK 全集和 SC、TW、HK、JP、KR 地区子集，可合并多个地区，并按需启用 Windows 字符精简、Nerd Fonts 加工和字体集打包。[实现细节与开发记录](AGENTS.md)

## 安装

需要 Python 3.10+ 和 Git。`han-grid fetch` 按 [版本锁](han-grid.lock.json) 从 Adobe 上游部分获取所需的静态字体和许可证，约 350 MB，存放在工作区的 `.han-grid/upstream/`。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
han-grid fetch
han-grid --help
```

早期版本以 Git 子模块存放上游仓库，完整历史超过 20 GB。已有的 `Src/SourceHanSans` 和 `Src/SourceHanMonoOldVersion` 检出若含锁定提交，会被直接使用，无需重新获取；不再需要时可以删除，并移除 `.git/modules/Src`。

Windows PowerShell 使用 `.venv\Scripts\Activate.ps1` 激活。也可通过 `python -m han_grid` 调用。Nerd 加工另需支持 Python、`fontforge` 和 `psMat` 的 FontForge。

## 构建字体

```sh
han-grid build
han-grid build --languages sc jp --default-region jp --format both --family-name "Example Mono"
han-grid build --languages kr --format ttf --weights Regular Bold --styles upright
han-grid build --full --regions sc jp
```

默认生成 SC 子集的七个字重及直立、斜体，共 14 个独立 OTF。默认家族名为 `Han Grid Mono`，字体版本为 `1.200`，输出到工作区的 `dist/han-grid/`。TTF 和同时生成两种格式分别使用 `--format ttf` 和 `--format both`。

`--languages` 生成所选地区的一个联合子集。组合含 SC 时默认采用 SC 字形，其余情况下默认采用第一个地区。`--default-region` 可从所选地区中改选。地区子集沿用上游定义，SC 也可能包含部分繁体字、假名和注音。

`--full` 为五个地区分别构建全覆盖版本。`--regions` 可筛选默认显示地区。其他常用参数包括 `--weights`、`--styles upright|italic|both`、`--jobs`、`--font-version` 和 `--output`。`--keep-going` 让部分字重失败时，其余字体继续进行 Nerd 加工和打包，最终仍以失败状态退出。命令失败时加 `--debug`（或设置 `HAN_GRID_DEBUG=1`）可显示完整的错误堆栈。

### 字宽规则

终端、编辑器和网页的等宽排版都按 Unicode 东亚宽度（East Asian Width）决定字符占几列，字体的推进量必须与之一致，否则字符会重叠或留出空隙。构建时为每个已编码字符设定推进量，并在每个产物上用 HarfBuzz 逐字检查：

| 东亚宽度 | 示例 | 推进量 |
| --- | --- | --- |
| W、F（宽、全角） | 汉字、假名、谚文、`，。「」！` | 1000（两格） |
| Na、H、N（窄、半角、中性） | 英数、`ｱ`、`◦ ⌘ ❯` | 500（一格） |
| A（歧义） | `“ ” ‘ ’ — … • · ※ × ° → ① ■ ●`、制表符 | 由 `--ambiguous-width` 决定 |
| Mn、Me（非间距附标） | U+0301 | 0 |

`--ambiguous-width wide`（默认）让歧义宽度的标点和符号占两格，与中日韩环境下的排版习惯一致；歧义宽度中的带调字母、希腊和西里尔字母及拉丁上标数字仍占一格。终端需同时开启「歧义宽度字符按双宽显示」，否则终端仍按一格排列，例如 iTerm2 的 *Ambiguous characters are double-width*、GNOME Terminal 的 *Ambiguous-width characters: Wide*、WezTerm 的 `treat_east_asian_ambiguous_width_as_wide = true`，以及 Vim 的 `set ambiwidth=double`。没有此项设置的终端（如 Windows Terminal、VS Code 集成终端）始终按一格排列歧义字符，请使用 `--ambiguous-width narrow` 构建，所有歧义字符都占一格。

两格字形优先使用 Source Han Sans 的全角设计，一格字形优先使用已有的半角设计。上游没有对应宽度的字形时，加宽只居中不缩放；收窄时，贴边的制表符和方块仍按比例拉伸以保持拼接，其余符号则绕墨迹中心等比缩放，保持圆形不变形。支持 OpenType 的应用仍可用 `hwid`、`fwid` 或 U+FE00、U+FE01 选择另一种宽度。

旧版本只把弯引号等少数字符固定为一格，另有约 230 个歧义符号在 HarfBuzz 中的宽度与 `wide` 规则不符（`narrow` 规则下约 780 个），而且一些圆点、项目符号的墨迹偏离格子中心。请用 `python scripts/check_grid_shaping.py --widths-only` 检查已安装的旧字体。

## Windows CJK 精简

```sh
han-grid build --languages sc jp --trim-windows
han-grid build --full --regions sc --trim-windows --collection
han-grid trim path/to/base.otf --output dist/trimmed
han-grid trim path/to/build-manifest.json --nerd --collection --output dist/trimmed
```

精简仅过滤 CJK 字符，保留非 CJK 字符、获准基础字符的现有变体和必要的排版字形。单地区使用对应清单，地区组合使用所选清单的并集，全集使用四份清单的并集。HK 参考 TW。独立 `trim` 接受基础字体或其清单，保留输入文件。精简在 Nerd 补丁前执行。

工具随附编码清单，可直接精简。重新提取时，将自己的参考字体按 `zh-cn`、`zh-tw`、`ja-jp`、`ko-kr` 分目录放置。工具读取各地区所有 OTF、TTF、OTC 和 TTC 成员。

```sh
han-grid extract-windows --source Tools/WindowsLocalizedFonts --output data/windows-cjk
han-grid build --trim-windows --windows-catalog data/windows-cjk
```

省略参数时，提取默认使用上述目录，构建优先读取工作区的 `data/windows-cjk/`，其次使用随附清单。

## 盲文

```sh
han-grid build --braille circle
han-grid build --braille rectangle
han-grid build --braille gapless
han-grid build --braille preserve
```

默认生成 256 种单格圆点盲文。`rectangle` 改用矩形点，`gapless` 让点块在字体默认行距下横纵相接，`preserve` 保留该阶段输入或 Patcher 生成的设计。Nerd 加工也支持 `--braille`。应用自定义行距时，实际拼接以应用使用的行距为准。

## Nerd Fonts 和字体集

自行准备本地 FontPatcher，放入 `Tools/FontPatcher/` 或 `Tools/FontPatcher.zip`。可用 `--patcher` 指定本地目录或 ZIP，并用 `--fontforge` 指定可执行文件。

```sh
han-grid build --languages sc jp --format both --nerd --collection
han-grid nerd path/to/base.ttf --output dist/patched
han-grid collect path/to/build-manifest.json --output dist/release
```

Nerd 加工保留已有普通文本字符及其字宽。未经精简的全集须先精简才能加工，精简后的全集与地区子集都受每个字体 65,535 个字形的上限约束。测试可使用 `--skip-nerd-glyph-check` 跳过容量预检，最终字体仍需通过校验。容量不足时可减少地区。

新增 Nerd 私用区图标按墨迹范围使用 500 或 1000 单位的推进量。Powerline 拼接符号保留少量用于贴合相邻字格的伸出。终端若按 Unicode 自行给私用区字符分配单列，显示仍取决于终端的列宽规则。

Nerd 加工和独立精简也接受 `--jobs`。每个 Nerd 任务各运行一个 FontForge 进程，处理接近容量上限的字体时每个任务约需数 GB 内存。

`--collection` 或独立的 `collect` 将 TTF 打包为 TTC、OTF 打包为 OTC。基础字体与 Nerd 版本分别打包，独立文件继续保留。成员版本或盲文设计不同会提示并继续。重复的 PostScript 名称会报错。

文件名格式为 `FamilyName-字重样式-地区组合[-WinTrim][-NF].扩展名`。全集使用 `CJK`，字体集用 `Collection` 代替字重样式。字体菜单保留指定的家族名，Nerd 版本追加 `NF`。如需同时安装不同地区的同样式字体，请为它们指定不同家族名。

## 更新与输出

```sh
han-grid update
han-grid update --sans-version 2.005R --mono-version 1.002
han-grid --workspace /path/to/project build --languages sc jp
```

`update` 将选定的上游版本写入版本锁，`fetch` 只下载版本锁中缺失的部分。

普通构建使用 [版本锁](han-grid.lock.json)。需要切换上游版本时运行 `update`，再重新构建。构建清单会指向上游差异报告，便于查阅新增字符与各地区字形变化。

构建、精简、Nerd 加工和打包各写一份清单，记录文件路径、完整性摘要及失败项。发布目录可连同清单和许可证一起移动。运行中间产物、字体和本地参考字体由 Git 忽略。工具空闲时可清理缓存和日志，上游对象清除后需重新获取锁定来源。

构建、精简和 Nerd 加工会检查每个字形的横向墨迹和推进量。清单中的 `glyph_geometry` 记录检查数量、越界示例和 Nerd 图标宽度统计。新构建的字体若有字符的推进量不符合字宽规则，或弯引号超出字格，会中止发布。斜体和附标有正常的伸出情况，其他可疑边界留在清单中供复核。

## 自动发布

推送 `v*` 标签，或在 Actions 页面手动运行 *Release* 并填写标签，[发布工作流](.github/workflows/release.yml) 会自动配置环境（Python、FontForge、HarfBuzz，按哈希校验的 Nerd Fonts FontPatcher 3.5.1），为五个地区的全部 31 种组合各运行一次：

```sh
han-grid build --languages <组合> --trim-windows --default-region <默认地区> --format otf \
  --family-name "Han Grid Mono" --nerd --collection --jobs 4 --output ./dist
```

默认地区按 `tw sc hk jp kr` 的顺序取组合中第一个出现的地区。每种组合都会逐字检查宽度，然后打包为一个 ZIP 上传到草稿 release，全部成功后才正式发布。ZIP 只包含最终字体和许可证：

```text
HanGridMono-SC+JP/
  OTF/        14 个基础字体
  OTF-NF/     14 个 Nerd Fonts 版本
  OTC/        基础与 NF 字体集
  LICENSES/   OFL-SourceHanSans.txt、OFL-SourceHanMono.txt、NerdFonts/
```

同时含 SC 和 KR、且还含其他地区的 7 种组合（SC+TW+KR、SC+HK+KR、SC+JP+KR、SC+TW+HK+KR、SC+TW+JP+KR、SC+HK+JP+KR、SC+TW+HK+JP+KR），精简后的基础字体已有 55,000 至 64,000 个字形，再加上约 10,600 个 Nerd 图标会超出单个字体 65,535 个字形的上限，因此这些组合只发布基础字体和基础字体集，不含 `OTF-NF`。名单在 [scripts/release_matrix.py](scripts/release_matrix.py) 中，更新上游版本后应重新核对。

字体家族名不能使用 Adobe 的保留字体名「Source」，否则违反 OFL 第 3 条。

## 兼容性与检查

macOS 可用 CoreText 检查等宽标记。Windows 和 Linux 的完整构建与显示流程仍待实机验收。HarfBuzz 脚本以默认、简中、繁中、港繁、日文和韩文六种语言逐字排版每个已编码字符，确认推进量符合字体记录的字宽规则，需安装 `hb-shape`。其余检查针对 SC+JP Regular 的基础与 NF 产物。

```sh
python -m unittest discover -s tests -v
swift scripts/check_coretext_mono.swift path/to/generated-font.otf
python scripts/check_grid_shaping.py path/to/generated-sc-jp-regular.otf
python scripts/check_grid_shaping.py --quotes-only path/to/generated-font.otf
python scripts/check_grid_shaping.py --widths-only path/to/any-han-grid-font.ttf
ruff check . && ruff format --check .
```
