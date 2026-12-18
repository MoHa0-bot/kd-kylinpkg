# 开发与发布说明

## 目录结构

```
kylinpkg/             # Python 源码（CLI、gui/ PyQt5 界面、gui_tk.py 回退界面、apt 隔离 root、下载器等）
bin/                  # 源码树入口：kylinpkg、kylinpkg-gui
collector/            # 在原始主机运行的收集脚本
docs/                 # 麒麟软件源汇总原始文档
examples/             # 示例源配置
packaging/            # deb 打包脚本、desktop 文件、图标
tests/                # unittest 测试
CHANGELOG.md          # 版本记录
```

## 本地开发

```bash
cd kd-kylinpkg   # 仓库根目录

./bin/kylinpkg --version
./bin/kylinpkg doctor
./bin/kylinpkg-gui
```

运行单元测试（有 DISPLAY 时会包含 GUI 冒烟测试）：

```bash
python3 -m unittest discover -s tests -v
```

联网集成测试（会访问麒麟镜像，默认跳过）：

```bash
KYLINPKG_NET_TESTS=1 python3 -m unittest tests.test_integration -v
```

构建 deb：

```bash
./packaging/build-deb.sh
# 输出 dist/kylinpkg_<version>_all.deb
```

## 版本迭代流程

版本号以 `kylinpkg/__init__.py` 的 `__version__` 为唯一来源；`pyproject.toml` 通过 `setuptools.dynamic` 自动读取。

1. 更新 `kylinpkg/__init__.py`：
   ```python
   __version__ = "0.2.1"
   ```
2. 如果收集脚本有改动，同步更新 `collector/kylinpkg-collect.sh` 里的 `VERSION`。
3. 更新 `README.md`、`packaging/README.md` 中出现的 deb 文件名。
4. 更新 `CHANGELOG.md`：
   - 把 `[Unreleased]` 内容整理到新的 `[x.y.z] - YYYY-MM-DD`；
   - 补充 Added / Changed / Fixed / Security；
   - 更新底部 compare/release 链接（把 `OWNER` 换成实际 GitHub 账号）。
5. 运行全部测试并构建 deb：
   ```bash
   python3 -m unittest discover -s tests -v
   ./packaging/build-deb.sh
   ```
   如果 `README.md` 有改动，先重新生成 PDF 使用手册（随 deb 分发、GUI“帮助→使用手册”打开）：
   ```bash
   python3 packaging/build-doc-pdf.py
   ```
6. 提交并打 tag：
   ```bash
   git add -A
   git commit -m "release: v0.2.1"
   git tag -a v0.2.1 -m "kylinpkg v0.2.1"
   git push origin main
   git push origin v0.2.1
   ```

推 tag 后，GitHub Actions 的 release workflow 会构建 deb 并挂到 Release 附件。发布前请确认 tag 与 `__version__` 一致（workflow 会校验）。

## 新增源预设

1. 在 `kylinpkg/presets.py` 的 `PRESETS` 中增加 `_p(...)` 条目；
2. 更新分组/架构/注意事项；
3. 在 `tests/test_presets.py` 中确认数量、ID 唯一、每行可解析；
4. 如文档有更新，同步 `docs/kylin-desktop-sources.md`。

## 代码约定

- Python 3.8 兼容，优先标准库，不引入运行时第三方依赖；唯一例外是图形界面：`kylinpkg/gui/` 使用 PyQt5（系统包 `python3-pyqt5`，麒麟 V10 为 5.14 / Qt 5.12，只用 ≤5.12 API，不依赖 QtSvg 等附加模块）。CLI 与核心逻辑仍保持纯标准库；
- 旧 tkinter 实现保留在 `kylinpkg/gui_tk.py`（过渡期兜底，`kylinpkg-gui` 在缺少 PyQt5 时自动回退，`--tk` / `KYLINPKG_GUI_TOOLKIT=tk` 强制使用）；修改 GUI 功能需同时考虑回退入口，移除此文件前保持其冒烟测试通过；
- GUI 独立逻辑（自动命名、参数整理、摘要行等）放 `kylinpkg/gui/logic.py`，不依赖 Qt 便于单测；Qt 冒烟测试用 `QT_QPA_PLATFORM=offscreen` 可无头运行；
- 界面配色为暗黑 / 浅色双主题，**默认暗黑**：样式集中在 `kylinpkg/resources/styles/app-dark.qss` 与 `app-light.qss`，由 `kylinpkg/gui/theme.py` 同步切换 QPalette 与 QSS；新增或修改控件颜色需同时更新两套样式，复选框/单选框标记图在 `resources/icons/`，QSS 中用 `@ICON_DIR@` 占位符引用；主题选择保存在 `QSettings("kylinpkg", "gui")` 的 `theme` 键；
- apt 操作必须走隔离 `AptRoot`，不要直接调用系统 `/etc/apt`；
- 下载相关代码必须保留 hash 校验、取消令牌和部分下载标记；
- GUI 文案不加省略号，按钮尽量单行；
- 新增命令/选项要补 `README.md` 和 `CHANGELOG.md`。

## 安全

- 不默认收集 `auth.conf`；凭据相关功能必须显式开启；
- 收集包必须校验 `SHA256SUMS`；
- 状态目录保持 0700、文件 0600；
- 不修改宿主 `/etc/apt`、`/var/lib/dpkg`、`/var/lib/apt`。

## 提交与 PR

- 一个 PR 聚焦一个功能/修复；
- 说明复现步骤、测试结果和影响范围；
- 涉及 UI 的改动附截图或文字说明；
- 涉及版本号/发布流程的改动请同时更新 CHANGELOG。
