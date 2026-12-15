# 更新记录

## 1.1.0（字体版本 1.200）

### 字宽

- 每个已编码字符的推进量改按 Unicode 东亚宽度确定：CJK 文字和全角符号占两格，半角英数占一格，在所有按 Unicode 计算列数的软件中一致。
- 新增 `--ambiguous-width wide|narrow`。默认 `wide` 让歧义宽度的标点和符号（`“ ” ‘ ’ — … • · ※ × ° → ① ■ ●`、制表符等）占两格；`narrow` 供无法调整歧义宽度的终端使用。
- 两格符号优先使用 Source Han Sans 的全角设计，不再把西文的窄字形放进两格。缺少对应宽度时，加宽只居中；收窄时贴边字形横向缩放以保持拼接，其余绕墨迹中心等比缩放。圆点、项目符号等不再偏离格子中心。
- Nerd 加工新增的非私用区符号（`⏻ ⏼ ⏽ ⏾ ❬ ❭ ❮ ❯ ❰ ❱`）按字宽规则缩放并居中。
- 与 1.0 相比，SC+JP Regular 在 HarfBuzz 中有 231 个字符的宽度与 `wide` 规则不符，与 `narrow` 规则不符的有 784 个；现在两种规则均为 0。

### 构建与发布

- 新增 `han-grid fetch`，按版本锁只获取所需的字体和许可证，约 350 MB，取代超过 20 GB 的 Git 子模块。已有的 `Src/` 检出仍可直接使用。
- TTF 增加 `gasp` 和智能丢失控制的 `prep`，改善无 hint 字体在 Windows 小字号下的显示。
- Nerd 加工和精简支持 `--jobs` 并行，单个字体的任何错误都写入清单，不再中断其余字体。
- 新增 `--keep-going`、`--debug` 及 `HAN_GRID_DEBUG`；`--version` 更名为 `--font-version`，旧名保留为别名。
- NF 版本的名称 ID 3 与基础字体格式一致。
- 实现移入 `han_grid` 包（`merge`、`ttf`、`repair`），根目录脚本仅作兼容转发。`build_face` 拆分为以 `FaceSpec` 描述的多个阶段，容量精简与独立精简共用同一套子集逻辑。
- 新增 GitHub Actions：ruff 检查，三个平台的单元测试，以及 Linux 上的 SC+JP 构建和 HarfBuzz 检查。
- 新增发布工作流：为 31 种地区组合构建 Windows 精简、Nerd 和字体集产物，每种组合打包一个 ZIP，只含最终字体和许可证。字形超出 Nerd 容量的 7 种组合只发布基础字体。

### 验收（macOS，2026-12-15）

- 47 项单元测试，ruff 检查与格式检查通过。
- `build --languages sc jp --weights Regular --format both --nerd --collection --jobs 4` 在 2 分 18 秒内生成 8 个独立字体和 4 个字体集，无失败项。基础字体各检查 41,620 个字形，其中 260 个为合成的宽度变体；NF 字体各检查约 52,240 个字形，10,588 个图标为双格。
- 上述 8 个字体及 `build --full --regions sc --trim-windows` 的精简全集，均通过 HarfBuzz 六种语言逐字宽度检查（约 31,800 至 44,850 个字符）和 CoreText 等宽检查。
- 在只有版本锁的空工作区中，`fetch` 用时 84 秒，随后成功构建 KR Bold Italic。

## 1.0.0（2026-11-25，字体版本 1.102）

- 首个版本：合并 Source Han Sans 2.005R 与 Source Han Mono 1.002，支持地区子集与联合、Pan-CJK 全集、Windows 精简、盲文、Nerd Fonts 和字体集打包。
- 弯引号默认使用一格窄体，U+FE01 和 `fwid` 选择全角。修复后 33 项单元测试通过；SC+KR Windows 精简版 Regular 与 Regular Italic 的 OTF/TTF 通过 HarfBuzz 边界检查和 CoreText 等宽检查。
- 全字形几何检查与 Nerd 图标宽度调整通过 35 项单元测试。SC+JP Regular 的基础 OTF/TTF 各检查 41,407 个字形，Windows 精简 OTF 检查 41,155 个字形；两种 Nerd 格式各有 10,175 个图标调整为双格。
