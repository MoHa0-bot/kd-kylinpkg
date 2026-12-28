# 版本记录

本项目的版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)：
主版本号.次版本号.修订号。日期格式为 `YYYY-MM-DD`。

## [Unreleased]

- 计划中：下载并发/断点续传、图形化 SSH 导入；过渡期结束后移除 tkinter 回退界面（`gui_tk.py`）。

## [0.7.0] - 2026-12-28

### 新增

- CLI 新增 `search -p <profile> <关键字>`，在隔离 apt 索引中按包名字面子串搜索，支持架构、结果上限、JSON 和仅使用缓存索引。
- PyQt5 与 tkinter 界面新增「搜索包名」，可多选结果加入下载列表。
- 增加本地 apt 索引与搜索过滤测试，更新使用手册。

## [0.6.0] - 2026-12-18

### 新增：双配色模式（暗黑 / 浅色，默认暗黑）

- **PyQt5 界面**新增暗黑 / 浅色两套配色，**默认暗黑模式**：顶部右侧按钮 **“切换浅色 / 切换暗黑”** 与菜单栏 **外观 → 暗黑模式 / 浅色模式** 均可一键切换，当前选择写入 `QSettings("kylinpkg", "gui")` 的 `theme` 键，下次启动沿用；首次运行或没有保存记录时仍为暗黑。
- 主题资源拆分：`kylinpkg/resources/styles/app-dark.qss`（默认）与 `app-light.qss`；`kylinpkg/gui/theme.py` 新增 `THEME_DARK` / `THEME_LIGHT` / `DEFAULT_THEME`、`normalize_theme`、`theme_label`、`current_theme`、`build_palette`、`load_saved_theme`、`save_theme` 等统一入口，切换时同步更新 QPalette（Fusion 自绘的复选框 / 单选框 / 下拉箭头 / 消息框 / 文件对话框等）与 QSS，未知主题名回退暗黑。
- 暗黑配色覆盖主窗口、卡片、表格 / 表头、输入框、下拉弹出层、文本编辑与日志区、菜单栏 / 菜单、滚动条、进度条、工具提示、状态栏与主要 / 删除按钮的悬停、按下、禁用、选中状态；新增复选框与单选框自绘指示器（`resources/icons/checkbox-check.png`、`radio-dot.png`，QSS 通过 `@ICON_DIR@` 占位符替换为实际图标目录，不依赖 QtSvg）。
- 旧的 tkinter 过渡回退界面（`gui_tk.py`）保持原样；双配色仅在 PyQt5 界面生效。
- 版本号 0.5.0 → 0.6.0；`README.md`、`packaging/README.md`、`CONTRIBUTING.md` 同步双配色说明与主题开发约定，并重新生成 PDF 使用手册。

### 测试

- `tests/test_gui_qt_smoke.py` 新增 2 项：默认暗黑；主题名归一化 / 别名 / 非法回退；两套 QSS 与调色板内容、占位符替换及标记图存在；顶部按钮点击与「外观」菜单切换、动作勾选同步、状态栏提示；QSettings 持久化读写、无效值回退，以及测试 / 无头环境下不写入用户配置。

## [0.5.0] - 2026-12-18

### 新增：PyQt5 图形界面（tkinter 作为过渡期兜底）

- 图形界面默认改用 **PyQt5**，界面重做为浅色卡片风格：顶部标题与快捷操作按钮、源配置 / baseline 两张并排卡片（带搜索栏与表格）、两列下载参数网格、可拖动分隔的日志区、带进度条与状态目录提示的状态栏；QSS 主题集中在 `kylinpkg/resources/styles/app.qss`，中文字体自动回退，启用高 DPI 适配。
- 代码拆分为 `kylinpkg/gui/` 包：`main_window.py`（主窗口、参数与后台任务）、`theme.py`（QSS 与图标）、`widgets.py`（Card / DataTable / LogView / BaseDialog / 文件选择与剪贴板工具）、`logic.py`（不依赖 Qt 的纯逻辑：自动命名、搜索匹配、摘要行等）、`dialogs/`（导入源配置、导入 baseline、baseline 查看器、预设、源配置编辑器、收集包导入、版本选择、任务记录、架构选择）。
- 原有功能全部对齐：预设创建、源配置编辑（配置名称 / 目标架构 / 隔离缓存、文件编辑与右键复制粘贴、只读 keyring）、baseline 查看器的实时搜索与复制/导出、收集包与 sosreport 导入（文件/目录选择默认打开用户桌面）、版本多选、任务记录（重新下载 / 应用到当前参数 / 删除）、清缓存、使用手册与关于。
- 后台解析 / 下载保留原 `CancelToken` 中断语义，改由工作线程通过 QObject 信号回主线程更新日志与状态，忙碌时按钮置灰、可点“中断”，与原实现一致。
- 旧 tkinter 实现保留为 `kylinpkg/gui_tk.py`：`kylinpkg-gui` 优先启动 PyQt5，导入失败时自动回退 tkinter；`--tk` 或环境变量 `KYLINPKG_GUI_TOOLKIT=tk` 可强制使用旧界面，计划下个版本移除。
- 打包与配置：deb `Depends` 增加 `python3-pyqt5`（过渡期保留 `python3-tk`），`pyproject.toml` 增加 `[project.optional-dependencies] gui = ["PyQt5>=5.14"]` 并把 QSS 纳入 package-data，CI / Release workflow 安装 `python3-pyqt5`。
- 窗口 WM_CLASS 在 Qt 下验证为 `Kylinpkg`，与 `.desktop` 的 `StartupWMClass=Kylinpkg` 保持一致。
- 紧凑布局：窗口最小高度按布局真实最小高度计算（约 687px），并收紧表格 / 日志区最小高度与内边距、源/基线表格名称列自适应宽度，修复在小屏或缩放后窗口被压扁时卡片内表格与按钮重叠、出现横向滚动条的问题；恢复上次分隔位置时也会钳制到合法范围。

### 测试

- 新增 `tests/test_gui_qt_smoke.py`（无显示环境自动使用 `QT_QPA_PLATFORM=offscreen`）：主窗口列表与搜索、下拉框保留全量选项、参数联动、按钮文案无省略号、“更多”菜单、中断与回调任务、清理缓存、全部对话框可构建、收集包默认桌面目录、baseline 查看器过滤、版本多选加入、最小窗口尺寸下卡片不重叠且无横向滚动条；源配置编辑器复制/只读 keyring/改名/改架构；日志区只读复制。
- 原 tkinter 冒烟测试迁移为 `tests/test_gui_tk_smoke.py`，导入改为 `kylinpkg.gui_tk`，继续覆盖回退界面。

### 变更

- 版本号 0.4.1 → 0.5.0；`README.md`、`packaging/README.md`、`CONTRIBUTING.md` 同步 PyQt5 界面说明、依赖与测试方式，并重新生成 PDF 使用手册。

## [0.4.1] - 2026-11-27

### 新增：修改源配置的名称与目标架构

- **GUI**：「查看/编辑 apt 源配置」对话框顶部新增 **配置信息** 区，可直接修改 **配置名称** 与 **目标架构**（逗号分隔多个，或点 **选择** 在勾选框里挑），点 **应用** 生效，回车即可提交；旁边提供 **清空隔离缓存** 按钮。区下方一行显示状态目录、默认基线、源条数、来源类型与是否含凭据。
- 新增 `profile.rename_profile()`：改名时一并迁移 `profiles/<名>` 与 `roots/<名>`（隔离 apt 索引），**无需重新下载索引**；同步更新 `history.json` 里的 profile 引用（原名保留在 `profile_previous`）；`profile.json` 的 `name` 字段保持创建时的原名，历次改名记入 `previous_names`，便于溯源；目标名已存在时拒绝，`force` 才覆盖；迁移中途失败会把已挪动的 roots 回滚。
- 新增 `profile.update_architectures()`：架构归一化并去重，`all` 忽略，至少一个真实架构；与已绑定基线不兼容或基线已失效时默认报错，`allow_unbind` 则解绑后继续；改完自动重算警告（`deb [arch=...]` 与目标无交集的源会被点名），重算失败会回滚架构，不留下解析不出源的 profile。
- 新增 `history.rename_profile()`：任务记录随配置改名同步更新，`history redo`/`应用到当前参数` 不再因改名而失效。
- 列表与查询统一以**目录名**为当前有效名称（`load_profile`/`list_profiles`），改名后 `profile list`、GUI 列表立即显示新名。
- **CLI**：新增 `profile rename <旧名> <新名> [--force]` 与 `profile set-arch <名称> <架构> [--unbind-baseline]`。

### 修复：源配置内容无法复制

- 「查看/编辑 apt 源配置」的编辑区此前既不能 `Ctrl+C`（麒麟默认 Tk 未绑定 `<<Copy>>` 虚拟事件），也没有右键菜单，长行只能横向拖选。现在支持 **Ctrl+C / Ctrl+A / Ctrl+V / Ctrl+X**、**右键菜单**（剪切 / 复制 / 粘贴 / 全选，按当前状态自动置灰）与 **Shift+F10**。
- 编辑器上方新增 **全选 / 粘贴 / 复制全部** 三个按钮，**复制全部** 一键把整份文件放进剪贴板并同时占用 X11 PRIMARY 选区（终端中键可直接粘贴）。
- keyring 等**只读文件**不再把 Text 切到 `disabled`（那样会连选中都做不到），改为保持 normal 只屏蔽按键输入，因此只读文件也能选中、`Ctrl+A`、复制全部。
- 新增 `make_text_copyable()` 取代 `make_readonly_text_copyable()` 内部实现：改为**按实例绑定** `<<Copy>>` / `<<SelectAll>>`，不再用 `bind_class` 全局覆盖所有 Text 的复制行为（会和自定义菜单互相干扰）。旧函数保留为兼容包装，日志区、baseline 详情、预设预览等调用点行为不变。
- 新增 `attach_entry_menu()`：配置名称、目标架构等输入框支持右键菜单与 `Ctrl+A`，readonly 下拉框也能拷出内容。
- 顺手修正编辑区的两个交互问题：验证（`验证` 按钮）不再清除未保存标记导致误报；标题栏以 `*` 标示未保存状态；`Ctrl+S` 直接保存。

### 测试

- 新增 `tests/test_profile_rename.py`（12 项）：改名迁移 profiles/roots、`previous_names` 与磁盘原文、重名拒绝、`--force` 覆盖、非法名拦截、任务记录引用更新；架构归一化/去重、拒绝 `all`、架构警告重算、基线不兼容报错与解绑、基线失效时解绑。
- `tests/test_gui_smoke.py` 新增 `test_profile_editor_copy_and_info`：编辑区选中复制、复制全部写剪贴板、只读 keyring 文件可选中复制、配置信息区控件存在。

## [0.4.0] - 2026-11-27

### 新增：从 sosreport 导入 apt 配置与 dpkg 基线

- **sosreport 解包目录一键导入**：`bundle inspect` / `bundle import` 现在同时接受 sosreport 解包目录（自动识别，需要 `etc/apt` + `sos_commands`），与收集包同一入口得到 profile + baseline。apt 配置（sources / preferences / trusted.gpg.d）复用 rootfs 导入路径；`Signed-By` 缺失的 keyring 沿用现有容错（警告并保留原路径）。
- **baseline 由 dpkg -l 重建**：新增 `kylinpkg/sosreport.py`，把 `sos_commands/dpkg/dpkg_-l` 中 `ii`（已安装）记录重建为简化 status（Package/Status/Version/Architecture/Description，无 Depends 字段），自动剥离 Multi-Arch `:arch` 后缀、按包/架构去重；`rc`、`iH`（含 `iHR` 错误标志行）等非已安装状态跳过并计数警告。`baseline import` 新增 `--from-sosreport DIR` 单独入口；baseline 元数据 `origin.kind=sosreport`，警告写入 meta。内核列、baseline 查询/查看器等现有能力直接可用（无 linux-generic 元包时回退 linux-image，与收集包一致）。
- **GUI**：「导入其他主机配置」对话框新增 **“选择目录”** 按钮（sosreport 解包目录），提示文案说明重建限制；导入日志区显示来源类型（收集包 / sosreport）与全部警告。
- **验证**：`tests/test_sosreport.py` 8 项（识别、dpkg -l 解析含 iHR/多架构/去重/坏行、status 重建回环、inspect、bundle 导入与 --force、缺 dpkg -l 报错），另含**本地 file: 源集成测试**：构造 app Depends libfoo、libfoo 已在重建基线中，增量 resolve 只下载 app（已安装依赖正确跳过），空基线对照下载两者——验证无 Depends 字段的重建基线增量行为正确。真实 sosreport 样例（Kylin V10 SP1 2403，2140 已安装包）端到端导入、内核列与 baseline 查询验证通过。
- 版本号更新为 0.4.0。

### 修复

- GUI「导入其他主机配置」的 **“选择目录”** 按钮此前未指定默认目录，从 deb 安装启动时（工作目录 `/opt/kylinpkg`）会打开该目录；现在与 **“选择文件”** 一致，默认打开当前用户桌面（麒麟 `~/桌面`、通用 `~/Desktop`，缺失时回退用户主目录）。`gui._pick_dir()` 新增 `initialdir` 参数，`tests/test_gui_smoke.py` 补充两个按钮初始目录的冒烟校验。

## [0.3.10] - 2026-11-19

### 新增

- GUI 下载参数区新增 **“追加到现有目录”** 复选框（仅在勾选“下载后生成离线 apt 源”时可用）：勾选后向已有输出目录分批补包，只要求 profile/架构/基线一致、不再比对请求包列表，下载后自动合并 manifest 的 `packages`/`requested`/`version_plans` 并重生成离线源索引，解决多次下载到同一目录时“输出目录已有不同任务的结果”的报错。同名包哈希不同、profile/架构/基线不一致时仍报错。`downloader.download`/`download_plans` 新增 `merge` 参数，CLI `download` 新增 `--merge` 选项。
- GUI 输出目录行新增 **“自动命名”** 按钮：按当前「源配置 + 软件包 + 架构」生成输出目录名（包名去 `:arch`/`=version` 后缀并 slug 化，超 40 字符截断），并写回输出目录输入框。

### 变更

- GUI“包含 Recommends”复选框文案改为 **“包含推荐依赖”**，更直白易懂。
- README 章节标题「两个一等公民」改为**「两个核心配置」**，措辞更直白易懂，避免编程术语黑话；PDF 使用手册同步重生成。

### 修复

- GUI 日志区（以及 baseline 查看器详情、源预览等只读文本框）此前处于 `disabled` 状态，无法选中文本，也不能右键或 `Ctrl+C` 复制，导致下载打印的日志难以提取。现在这些只读文本框支持**选中文本、右键菜单复制/全选、`Ctrl+C` / `Ctrl+A`**；无选中时复制光标所在整行。新增 `gui.make_readonly_text_copyable()` 统一接入，`tests/test_gui_smoke.py` 补充只读日志区复制能力的冒烟校验。

### 测试

- 新增 `tests/test_downloader_merge.py`：覆盖追加合并放宽 requested 指纹、profile/架构/基线不一致仍报错、非合并模式仍拒绝不同请求。

## [0.3.8] - 2026-11-19

- 变更：收集脚本 `collector/kylinpkg-collect.sh` 默认输出目录由 `/tmp` 改为**当前用户的桌面**（麒麟 `~/桌面`、通用环境 `~/Desktop`，缺失时回退用户主目录），并把收集文件属主统一交还给真实用户（`sudo`/root 运行时同样生效）；收集完成后结尾新增提示“请将收集文件提交到技术人员，输出位置：…”。脚本 `VERSION` 0.2.6 → 0.2.7，`collector/README.md` 同步更新。
- 变更：版本号 0.3.7 → 0.3.8，`README.md`、`packaging/README.md` 的 deb 文件名同步，重新生成 PDF 使用手册并构建 deb。

## [0.3.7] - 2026-11-05

- 新增：baseline 支持**打开查询包信息**。CLI 新增 `baseline query <名称> [关键词]`：按包名/版本/架构/状态检索，支持 `--exact`（包名精确匹配）、`--installed`、`--arch`、`--all-fields`（搜 Depends、Description 等全部字段）、`--raw`（原始 Deb822 段落）、`--json`（含完整字段与原文）、`--limit`、`--builtin`；默认表格最多 50 条，JSON 默认不限制。`baseline show` 仍只输出基线元数据 JSON。
- 新增：查询时若 state 中没有该基线，自动回退到随包分发的内置快照，因此**未导入或已手动删除的内置基线**也能查；`--builtin` 可强制读内置数据，与 state 中的同名基线区分。`kylinpkg/baseline.py` 新增 `open_baseline` / `filter_records` / `query_baseline` 共用接口，包记录同时保留完整字段与原始 status 段落。
- 新增：GUI 的 dpkg 初始状态面板增加 **“查看包信息”** 按钮，双击基线条目也可打开查看器；对话框可切换已导入基线与内置基线、实时搜索（可勾选仅已安装/搜索全部字段）、在右侧查看选中包的完整原始 status 段落，底部支持 **“复制包信息”** 与 **“导出筛选结果”**（把全部匹配段落另存为 .txt）。列表最多显示 500 条，导出不受显示上限影响。
- 变更：`README.md` 增加「打开并查询 baseline 里的包」章节与 GUI 说明；新增 `tests/test_baseline_query.py`（7 项：原文保留、各类过滤、内置回退、CLI 表格/原始段落/JSON/参数接线），`tests/test_gui_smoke.py` 补充查看器构建与实时搜索的冒烟校验。
- 变更：版本号 0.3.6 → 0.3.7，`packaging/README.md` 的 deb 文件名同步，重新生成 PDF 使用手册并构建 deb。

## [0.3.6] - 2026-11-05

- 新增：基于 2026-11-05 新一批现场收集包新增 4 条「现场实测」源预设与 5 份内置现场基线。预设 45 → 49（新增 `v10-2107-实机` / `wl-2203-990-实机` / `wl-2303u1-990-实机` / `wl-2403u1-990-实机`），源行 218 → 230，带优先级配置的预设 12 → 14（wl-2303u1-990-实机、wl-2403u1-990-实机各带现场 `archive*.pref` 的 Pin-Priority 500 配置）。`docs/kylin-desktop-sources.md` 第九节同步扩充（分 2026-10 / 2026-11 两批说明）。
- 新增：内置现场基线 7 → 12 份：新增 `v10-2107`（amd64，1790 包）、`v10-0710`（amd64，1768 包）、`wl-2203-990`（arm64，1702 包，L410 整机）、`wl-2303u1-990`（arm64，1867 包）、`wl-2403u1-990`（arm64，2000 包）。V10-2107 / V10-0710 两台虚拟机源配置一致（预设合并为一条），但包列表不同，基线分列。本批 7 份 sp1-* 收集包与现有内置数据逐字节一致，未刷新。
- 变更：现场机器与官方清单的差异如实收录——V10 虚拟机无 partner juniper 源、archive2 走 `DEB/KYLIN_DEB` V10 suite；wl-2203-990 无 bugfix-limit suite 且未配置 preferences；wl-2303u1-990 无 bugfix-limit suite、partner 源走 `DEB/KYLIN_DEB` 的 `10_1-kirin9a0` suite；wl-2403u1-990 使用 OEM 硬件 990 专属 `10.1-2403-wayland-update1-oem-hw-990` suite（官方清单无对应条目）。
- 变更：baseline 列表（CLI `baseline list` / GUI 基线面板）的「内核」列扩展取值来源：`linux-generic`（及其 hwe 变体）元包缺失时回退到带版本号的内核镜像包（`linux-image-*-kr990`、`kylin-image-*-generic`），显示包名中的内核 release（uname 风格），麒麟 990 Wayland 与 V10 基础版机型因此也能显示内核版本；表头不再标注 linux-generic。
- 变更：内核列显示规则与镜像包回退逻辑写入 `README.md`（含 12 份内置基线总表）。

## [0.3.5] - 2026-10-30

- 新增：GUI 的 **apt 源配置（profile）** 与 **dpkg 初始状态（baseline）** 两个面板顶部各加一个**搜索栏**，按展示列（名称、架构，baseline 面板另含内核版本与来源）不区分大小写实时过滤列表；无匹配时列表清空并提示，下方下拉选择框仍保留全部可选值，不受搜索影响。
- 变更：dpkg 初始状态面板列表不再显示**"已安装包"**一列（窄窗口下挤压名称/内核列），列宽相应调整；包数仍可在导入完成提示与内置基线文档表格中查看。
- 修复：补上 packaging/README.md 中遗留的旧 deb 文件名（0.3.1）。

## [0.3.4] - 2026-10-30

- 新增：baseline 列表（CLI `baseline list` / GUI 基线面板）新增 **内核（linux-generic）** 一列，显示基线里已安装内核元包 `linux-generic`（及其 hwe 变体）的版本；`baseline import` 结果与 `baseline show` 同步输出。meta.json 新增 `kernel_version` / `kernel_versions` 字段：新导入的基线导入时写入，旧基线在首次列表时自动从 status 回填。
- 变更：基于 2026-10-30 最新一批现场收集包更新内置数据。内置现场基线 5 份 → 7 份：新增 `sp1-2303-arm64` / `sp1-2403-arm64`；`sp1-2503-arm64` 用新收集包刷新（已安装包 2133 → 2084）；其余 x86 四份数据与原有一致。
- 变更：`xc-2303-实机` 预设合入 arm64（2303 的 x86 / arm64 现场源配置一致，合并为一条）；`xc-2403u2` 注明 2403 的 arm64 实机源配置同样逐行一致。源行内容无变化（45 个预设 / 218 条源行不变）。
- 修复：补上 0.3.3 漏更的 CHANGELOG compare / release 链接。

## [0.3.3] - 2026-10-29

- 变更：现场实测预设 ID 更名 `xc-2203-field` / `xc-2303-field` / `xc-2503-field` → `xc-2203-实机` / `xc-2303-实机` / `xc-2503-实机`；名称规则（`validate_name`）相应扩展为支持汉字。
- 变更：内置基线改为**启动时自动导入**（幂等，CLI 与 GUI 均生效），baseline 列表直接可见可用；移除 GUI「从内置导入」按钮。用户手动删除的内置基线不再自动恢复；内置数据随包更新后自动覆盖刷新；启动前已手工导入的同名基线不会被覆盖（同步标记：state `baselines/.builtin-sync.json`）。`baseline import --builtin` 保留，用于改名导入或手工恢复。后续新增内置基线只需向 `kylinpkg/resources/baselines/` 添加条目，无需改代码。

## [0.3.2] - 2026-10-29

### 新增：现场实测源预设与内置 dpkg 基线（0.3.1 之后的全部变更）

- 新增：随包分发 5 份**内置现场基线**（dpkg 初始状态，`sp1-2203-x86` / `sp1-2303-x86` / `sp1-2403-x86` / `sp1-2503-x86` / `sp1-2503-arm64`），数据来自同一批 5 台 XC 通用版现场主机的收集包（status 以 gzip 存储，共约 2.2 MB）。`baseline list` 显示内置条目（带 *）；`baseline import --builtin <名>` 一键创建可编辑副本（省略名称时以内置名命名）；GUI 新增「从内置导入」按钮。与现场源预设（`*-field`）配合可在离线环境还原现场主机的完整状态。注意 2503 的 x86 / arm64 两份包列表不同，不可互相替代。
- 新增：内置 3 条「现场实测」XC 通用版预设（`xc-2203-field` / `xc-2303-field` / `xc-2503-field`），数据来自 2026-10 用收集脚本在 5 台现场主机采集的配置包。已去重：sp1-2503 的 x86 / arm64 配置一致合并为一条；sp1-2403 与官方清单 `xc-2403u2` 逐行一致，不再单列。现场机器与官方清单的差异如实收录：2203 / 2303 的 archive2 走 `DEB/KYLIN_DEB` 入口且无 bugfix-limit suite，2503 实际使用 `10.1-2503-bugfix` suite、Pin-Priority 550 一档。预设总数 42 → 45，`docs/kylin-desktop-sources.md` 新增第九节。
- 打包：`pyproject.toml` 新增 `package-data` 配置，`resources/` 下的图标与内置基线随 wheel/sdist 分发（此前的 wheel 配置遗漏了资源文件）。

## [0.3.1] - 2026-10-28

### 变更：GUI 界面优化

- **导入其他主机配置**对话框重排：拆为「1 · 选择收集包」「2 · 导入设置」两个分组，各输入行的灰色提示移到输入框下方独立成行，避免窄窗口下被裁剪；「导入」按钮改用蓝色强调样式，与主界面「下载」按钮一致。
- 收集包文件选择窗口默认打开**当前用户的桌面目录**（麒麟的 `~/桌面`、通用环境的 `~/Desktop`，缺失时回退用户主目录），不用再翻目录找收集包。
- 架构下拉选项去掉别名括号：直接显示 `amd64`、`arm64`、`mips64el` 等 dpkg 架构名（`i386`、`amd64,i386` 保留说明文字）；删除下载参数行右侧的灰色别名提示「aarch64→arm64，mips64→mips64el」。
- 修复窄窗口下顶部按钮显示不全：把「隔离 apt root…状态目录」长说明从顶部移到底部状态栏（窄窗口时优先让位），顶部按钮行改为先布局，窗口最窄时按钮仍完整可点。

## [0.3.0] - 2026-10-28

### 新增：下载任务记录（查询 / 重新下载 / 套用配置）

- 新增 `kylinpkg/history.py`：每次 `download`（CLI 与 GUI 共用入口，`downloader.download`/`download_plans`）无论成功、失败还是中断都会把任务配置（profile、架构、基线、软件包、Recommends/依赖/离线源选项、输出目录）和结果写入状态目录的 `history.json`，默认保留最近 200 条。
- CLI 新增 `history` 子命令：
  - `history list [--limit N] [--json]`：查询任务记录；
  - `history show <ID>`：详情，并打印可直接复制的**等价命令**（把历史配置套用到当前任务）；
  - `history redo <ID> [-o DIR] [--force] [--repo|--no-repo]`：按历史任务的配置重新解析并下载，输出目录等默认沿用原任务；
  - `history remove <ID>`、`history clear --yes`：管理记录（不影响已下载的文件）。任务 ID 支持唯一前缀缩写。
- GUI 顶部新增 **“任务记录”** 按钮：对话框可查询任务的时间/状态/profile/架构/软件包/输出目录，支持 **重新下载**（后台执行，日志区显示过程）、**应用到当前参数**（自动填入下载表单，双击记录同效；profile/baseline 已删除时给出明确提示并回退全量闭包）和删除单条记录。
- README 新增“下载任务记录”章节；版本号更新为 0.3.0。

## [0.2.9] - 2026-10-28

### 新增：PDF 使用手册与帮助菜单入口

- 新增 `packaging/build-doc-pdf.py`：把 `README.md` 渲染成 PDF 使用手册（`docs/kylinpkg-manual.pdf`，markdown → HTML → weasyprint 打印，A4 版式、页脚页码，表格/代码块防跨页拆断）。
- GUI 菜单栏 **帮助 → 使用手册** 用系统默认程序打开该 PDF；源码运行从仓库 `docs/` 查找，deb 安装后从 `/opt/kylinpkg/docs/` 查找，缺失时提示重新生成。
- `build-deb.sh` 打包时校验手册 PDF 已生成；`CONTRIBUTING.md` 发布流程补充“README 有改动先重新生成手册”的步骤。
- 版本号更新为 0.2.9。

## [0.2.8] - 2026-10-28

### 变更：导入收集包界面改名并内置资料下载

- GUI 顶部按钮“导入收集包”更名为 **“导入其他主机配置”**，对话框标题同步调整；导入过程的状态栏与日志文案一并更新。
- “导入其他主机配置”对话框顶部新增 **“下载收集脚本”** 与 **“使用手册”** 按钮，可把内置的 `collector/kylinpkg-collect.sh` 与 `collector/README.md` 另存到任意位置；脚本保存后自动赋予执行权限（755）。
- 内置资料按“源码仓库根目录 → `/opt/kylinpkg/collector`”两路查找，源码运行与 deb 安装均可使用。
- 同步更新 `README.md`、`collector/README.md` 与收集脚本输出中的按钮文案。
- 版本号更新为 0.2.8。

## [0.2.7] - 2026-10-28

### 修复：GUI 窗口与任务栏没有图标

- 新增随包分发的多尺寸 PNG 图标（`kylinpkg/resources/icons/`，16–256px），GUI 启动时通过 `iconphoto` 设置 `_NET_WM_ICON`，标题栏与任务栏恢复正常显示。
- `tk.Tk(className="Kylinpkg")` 写入 WM_CLASS，`.desktop` 补充 `StartupWMClass=Kylinpkg`，启动器可正确关联窗口。
- deb 打包时同时安装 hicolor 各尺寸位图（`build-deb.sh`）。
- 版本号更新为 0.2.7。

## [0.2.6] - 2026-10-27

### 源预设按官方外网源清单整体重建

- 数据源换成《银河麒麟桌面外网源.xls》（在线推送使用的正式源，外网），取代已过时的《银河麒麟桌面版软件源地址汇总.md》；纯文本副本写入 `docs/kylin-desktop-sources.md`。
- 预设从 26 个 / 88 条源行扩到 **42 个 / 208 条源行**，按 xls 的产线划分：XC 通用版 6、HWE 硬件启用栈 10、Wayland 24（麒麟 990 / 9006C / 9000C、盘古 M900、华为 Pangux·Flemingx·Panguy·Panguw），另保留 V10 非 SP1 历史预设 2 条。
- 预设 ID 改为产线命名 `xc-*` / `hwe-*` / `wl-*`，旧的 `sp1-*` ID 全部移除（破坏性变更，见 README“与旧版源汇总的差异”）。
- 2503 的 bugfix suite 按 xls 统一为 `10.1-2503-bugfix-limit`；新增 `*-update3`、`10.1-2403-wayland-*` 等 suite。
- HWE 源不再使用 `archive2` 的 `KY-V10-SP1-$(ARCH)` 桌面源，`$(ARCH)` 占位逻辑随之移除。

### 新增：预设自带的 apt 优先级配置

- `SourcePreset` 增加 `preferences` 字段，收录 xls 中 11 条配置的 `/etc/apt/preferences.d/kylin.pref`（`Pin-Priority`）。
- `profile.create_from_preset()` 在有 `preferences` 时写入 profile 的 `preferences.d/kylin.pref`，并追加一条警告提示核对 Pin-Priority 与本机版本。
- `preset_text()` 输出优先级段落；GUI 预设列表新增“优先级”列，详情头里显示是否带 `kylin.pref`。
- 测试新增优先级落盘校验；`test_presets.py` 的 26/88 硬编码更新为 42/208。

### 其他

- `examples/sp1-2503.sources.list` 改名并按新源更新为 `examples/xc-2503.sources.list`。
- 版本号更新为 0.2.6。

## [0.2.5] - 2026-10-27

### 许可相关

- README 新增“许可证”“商标与免责”两节：说明 MIT 条款要点，并声明本项目是独立第三方工具、非麒麟官方产品，MIT 不含商标授权。
- 新增 `packaging/copyright`（DEP-5 机器可读格式），构建 deb 时用它作为 `/usr/share/doc/kylinpkg/copyright`，不再直接塞裸 LICENSE 文本。
- deb `control` 的 Maintainer 改为 `mohao <mohao@users.noreply.github.com>`，并补 `Homepage`。
- `pyproject.toml` 补齐 `[project.urls]`；`license` 字段保留 TOML 表写法（Python 3.8 环境下 PEP 639 的 SPDX 字符串写法会让 `[project]` 变成非法配置），已加注释说明。
- 所有源文件（含测试、入口脚本、collector 脚本）头部加 `SPDX-License-Identifier: MIT` 与版权行。
- GUI“关于”对话框补上许可信息与商标免责说明。
- 版本号更新为 0.2.5。

## [0.2.4] - 2026-10-27

### 变更

- 同步最新修正版文档的命名：
  - 2303 / 2403 / 2503 统一使用“通用版”；
  - Kirin 990 原“新版”按新文档改为“2107版”；
  - 盘古归入“海思麒麟 · 盘古（Pangwu）”分组。
- 盘古术语更新为“华为海思的另一款芯片产品线，ARM64 架构，有专用版本分支”；
- 源行仍为 26 个预设 / 88 条 `deb` 源行，地址无变化；
- 版本号更新为 0.2.4，重新构建 deb。

## [0.2.3] - 2026-10-27

### 变更

- 按最新修正版源汇总重新同步 26 个预设 / 88 条 `deb` 源行；
- Kirin/Pangwu 相关 partner/feature 路径由 `10.1-`/`PART-10.1-` 更新为 `10_1-`/`PART-10_1-`；
- 第 12 条按修正版文档保留 `10.1-kirin9a0` 的 partner suite；
- 保留盘古（Pangwu）= 华为海思 / ARM64 的已确认说明；修正版文档术语表仍写“飞腾”，仓库 `docs/` 与预设继续使用已确认版本；
- 版本号更新为 0.2.3，重新构建 deb。

## [0.2.2] - 2026-10-27

### 修复

- 纠正盘古（Pangwu）说明：盘古是华为海思的芯片产品线，ARM64 架构，不是飞腾平台；同步修正 `presets.py`、`docs/` 和 README。
- 移除预设中的 `_LEGACY_NOTE`。修正版源数据已无 OCR 空格，源地址直接使用 `PART-10.1-kirin...`，不再提示用户手工替换。
- 预设名称/描述中的“普通版”统一改为“通用版”（2303、2503）。
- 预设与文档一致性测试不再做 OCR 空格归一，只保留重复组件归一；新增“预设名称/描述不含‘普通版’”断言。

### 变更

- 按最新修正版重新对齐：源行 86 → 88，更新 V10SP1-2107/0521-HWE 的 KY desktop / partner / 基础源；`$(ARCH)` 在创建 profile 时替换为主架构（amd64/arm64 已验证）。
- 版本号更新为 0.2.2，重新构建 deb。

## [0.2.1] - 2026-10-27

### 变更

- 按修正版《银河麒麟桌面版软件源地址汇总.md》重新解析并逐行核对 26 个源预设 / 86 条 `deb` 源行；
- 补充盘古（Pangwu）平台说明，两个盘古预设继续按 arm64 处理；
- `docs/kylin-desktop-sources.md` 同步修正版原文；
- 新增 `test_presets_match_corrected_document`，防止文档与预设再次漂移；
- 版本号更新为 0.2.1，重新构建 deb。

## [0.2.0] - 2026-10-26

首个面向 GitHub 管理/可安装 deb 的发布版本。

### 新增

- **隔离 apt root**：所有 apt 操作在独立 `Dir` 中完成，不修改本机 `/etc/apt`、`/var/lib/dpkg`、`/var/lib/apt`。
- **profile（apt 源配置）**：
  - 从本机、SSH、rootfs、导出的 `sources.list`/`sources.list.d` 导入；
  - 支持 `.list`、deb822 `.sources`、`preferences`/pin、keyring、`auth.conf`；
  - 源配置查看/编辑：GUI 编辑器和 `profile files/cat/set/edit/rm-file`；
  - `Signed-By` keyring 自动复制并改写为 profile 内路径；
  - 源配置指纹变化后自动刷新隔离索引。
- **baseline（dpkg status）**：
  - 从 status 文件、本机、SSH、rootfs、空基线导入；
  - 全量闭包与增量补包两种模式；
  - 基线架构与目标架构不一致时明确报错。
- **CLI**：`profile`、`baseline`、`preset`、`bundle`、`versions`、`update`、`resolve`、`download`、`repo`、`verify`、`list`、`gui`、`doctor`、`gc`。
- **GUI（tkinter）**：
  - profile/baseline 导入、绑定、删除；
  - 26 个麒麟源预设，支持预览和创建；
  - 架构下拉选择（amd64、arm64、mips64el、loongarch64、i386、amd64,i386）；
  - apt policy 版本查询、多选、指定版本/多版本下载；
  - “下载依赖”开关，可只下载当前包；
  - 解析/下载后台线程 + **中断**按钮；
  - **清理缓存**按钮；
  - 导入原始主机收集包；
  - 按钮文案去省略号、源配置按钮单行显示、删除按钮收窄。
- **26 个内置源预设**：解析自《银河麒麟桌面版软件源地址汇总.md》，覆盖 V10、SP1 2107/2203/2303/2403/2503、海思麒麟、盘古等；对 OCR 空格、重复组件、404 suite、`bugfix`/`bugfix-limit` 差异做了注释。
- **原始主机收集包**：
  - `collector/kylinpkg-collect.sh`：收集完整 dpkg status、apt 源、preferences、keyrings、系统元数据，生成带 `SHA256SUMS` 的 tar.gz；
  - `bundle inspect/import`：一键导入 profile + baseline；
  - 支持跨架构导入和 `auth.conf`（显式 `--with-auth`）。
- **版本下载**：
  - `versions` 查询所有可用版本（解析 `apt-cache policy`）；
  - `pkg=version` 精确版本；
  - 同一软件包多个版本分别解析、合并去重到一个 `debs/`、manifest 和离线源；
  - `manifest.json` 增加 `version_plans`、`with_dependencies`。
- **离线源**：`apt-ftparchive` 生成 `Packages`/`Packages.gz`/`Release`/`sources.list`，支持多版本共存。
- **缓存管理**：`gc --cache` / `--roots`，GUI 一键清理隔离索引和包缓存，保留 profile、baseline 和下载结果。
- **打包**：
  - deb 安装到 `/opt/kylinpkg`；
  - `/usr/bin/kylinpkg`、`/usr/bin/kylinpkg-gui` 软链；
  - `/usr/share/applications/kylinpkg.desktop` 和图标；
  - `packaging/build-deb.sh`。
- **默认输出目录**：`/tmp/kylinpkg-out/<profile>-<架构>`，可用 `-o` 或 `KYLINPKG_OUTPUT_DIR` 覆盖。
- **CI/发布**：GitHub Actions 运行测试、构建 deb；tag `v*` 自动发布。

### 变更

- apt 默认使用 `Acquire::ForceIPv4=true`，降低 IPv6 路由导致的卡顿。
- profile 导入后自动物化 `Signed-By` keyring 并改写源文件，便于跨机器复用。
- GUI 默认输出目录从当前目录改为 `/tmp/kylinpkg-out`。
- GUI 源配置按钮从两行合并为一行：`从预设创建 / 从本机导入 / 编辑源配置 / 更多 / 删除`；`导入源配置` 与 `从 rootfs 导入` 收进“更多”菜单。
- `pyproject.toml` 版本改为从 `kylinpkg.__version__` 动态读取。

### 修复

- 基线架构兼容性检查使用实际生效架构，而不是 profile 中记录的完整架构。
- 拒绝覆盖已有 baseline 时不再误删原数据。
- GUI 对话框在窗口尚未映射时 `grab_set` 失败的问题。
- GUI 任务取消、下载部分文件重试、索引指纹失效等问题。

### 安全

- 默认不收集/使用 `/etc/apt/auth.conf`，需要显式 `--with-auth`。
- 收集包默认权限 600，并在导入时校验 `SHA256SUMS`。
- 状态目录 0700，文件 0600；`profile show` 默认脱敏源里的凭据。
- 下载后按 apt 提供的哈希复核；本地 `file:` 源由工具复制并复核。

## [0.1.0] - 2026-10-26

内部初始版本。

### 新增

- 隔离 apt root 的核心验证：`Dir` 重定向、空 status 全量闭包、多 suite/多架构解析、`--print-uris` 计划、apt 下载与 hash 校验。
- 基础 profile/baseline 导入。
- `resolve` / `download` / `repo` / `verify` 的初版。
- 离线扁平 apt 源生成与 `file://` 回灌验证。
- 初步的单元测试与联网集成测试。

---

仓库地址：https://github.com/MoHa0-bot/kd-kylinpkg

[Unreleased]: https://github.com/MoHa0-bot/kd-kylinpkg/compare/v0.7.0...HEAD
[0.7.0]: https://github.com/MoHa0-bot/kd-kylinpkg/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/MoHa0-bot/kd-kylinpkg/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/MoHa0-bot/kd-kylinpkg/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/MoHa0-bot/kd-kylinpkg/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/MoHa0-bot/kd-kylinpkg/compare/v0.3.10...v0.4.0
[0.3.10]: https://github.com/MoHa0-bot/kd-kylinpkg/compare/v0.3.8...v0.3.10
[0.3.8]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.3.8
[0.3.7]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.3.7
[0.3.6]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.3.6
[0.3.5]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.3.5
[0.3.4]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.3.4
[0.3.3]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.3.3
[0.3.2]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.3.2
[0.3.1]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.3.1
[0.3.0]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.3.0
[0.2.9]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.2.9
[0.2.8]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.2.8
[0.2.7]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.2.7
[0.2.6]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.2.6
[0.2.5]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.2.5
[0.2.4]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.2.4
[0.2.3]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.2.3
[0.2.2]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.2.2
[0.2.1]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.2.1
[0.2.0]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.2.0
[0.1.0]: https://github.com/MoHa0-bot/kd-kylinpkg/releases/tag/v0.1.0
