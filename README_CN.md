# Ghostie Momo V2 · 桌面融合升级包

这是面向 `Flanahao/ghostie-momo-desktop-pet` 的**非破坏式 V2 迁移包**，不是原 Git 仓库的完整离线镜像，也不是已经完成 Cubism 绑定的商业成品。它包含真实可解码的动作帧、Python 升级实现、Windows 启动及安装脚本、分层 PSD 草稿、15 个动作曲线、Agent 提示词、可复现测试和离线预览。原项目的学习计划、存储、托盘和主要行为逻辑通过兼容层复用。

## 先看效果（不需要装软件）

解压整个 ZIP 后双击 `preview.html`。可以比较原始四帧散步、12 帧光流补间散步、24 FPS 待机/睡眠局部形变，以及透明探头、吃饭、抱杯、害羞等动作。深色背景下可以检查透明边缘。预览中的桌面是模拟窗口，不能代表 Windows 实机表现。

## Windows 启动方法（保留你原来的学习数据）

1. **退出正在运行的旧版桌宠**，备份原仓库的 `data/`（不要复制到新的空目录再误以为数据丢失）。
2. 解压到你自己选择的目录，例如 `D:\Ghostie_Momo_V2`。
3. 用 PowerShell 进入解压目录。安装需要 Python 3.12（Windows 的 `py` 启动器）和网络；如果使用现有仓库，不需要重新 Git clone。
4. 使用你的原仓库真实路径运行：

```powershell
.\setup.ps1 -Repo "D:\你的路径\ghostie-momo-desktop-pet"
.\start_v2.ps1 -Perf
```

不指定 `-Repo` 时安装脚本会尝试从公开 GitHub 地址克隆到 `upstream/`。本 ZIP 没有包含远程仓库的原始文件，因为生成环境无法下载 Git 仓库；如果网络不可用，请使用已存在的本地 checkout。

如果 PowerShell 的执行策略不允许脚本，请不要关闭全局安全策略，改为手动执行：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r "D:\你的路径\ghostie-momo-desktop-pet\requirements.txt" -r requirements-v2.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe run_momo_v2.py --repo "D:\你的路径\ghostie-momo-desktop-pet" --perf
```

安装成功后也可以双击 `START_V2.bat`（它会读取保存的仓库路径）。若想关闭补间，使用 `.\start_v2.ps1 -Walk keys -Perf`。

原仓库文件不被覆盖，数据仍由原来的 `main.py` 和 `state_store.py` 管理。回退只需退出 V2，再按原方式启动 `main.py`。新版本的性能报告是原仓库 `data/momo_v2_perf.json`，不会修改学习计划格式。

## 本包实际完成的部分

| 模块 | 交付状态 |
|---|---|
| 动作库 | 10 个播放剪辑（9 个动作类别＋原始步态对照），136 个播放帧，全部 384×384 RGBA |
| 待机、睡眠 | 每组 48 张局部网格形变帧，24 FPS 素材采样 |
| 散步 | 4 张原始步态关键帧＋8 张光流补间；12 帧/周期；源素材未删除 |
| 其他 6 类互动 | 眨眼、探头、开心、害羞、抱杯、吃饭的 4 帧剪辑与可配置时长 |
| 动画运行时 | 单调时钟、动作局部播放头、按时长选帧、眨眼单次插入、预加载、镜像、回退 |
| 桌面融合 | WinEventHook 位移通知、当前依附窗口约 33ms 查询、窗口位移差跟随、Z-order 矩形裁剪、去除探头画面中的假横条、鼠标穿透与透明度解耦 |
| 学习看板 | 启动原仓库 `main.py`，通过兼容层复用原实现；未在实际 Windows 验证 |
| Live2D 美术 | 24 个可读 PSD 图层及独立透明 PNG；可见像素分离草稿 |
| Live2D 动作 | 15 组 motion3.json 设计曲线和参数契约 |
| Live2D 实验运行时 | 真实导出模型的验证与 OpenGL FBO 加载路径；默认关闭，需要实际模型和外部 SDK |
| 测试 | 本环境执行 27 项单元测试、136 个图片完整解码与 Alpha 核验、PSD 合成一致性、Python/JS 语法检查 |

## 文件夹

- `momo_v2/`：兼容层、时钟、Qt 渲染器、Win32 追踪、Live2D 实验运行时。
- `assets/manifest.json`：Agent 可以直接读取动作文件、时长、方向、锚点与生成方法。
- `assets/frames/`：拆分后的透明单帧及未插值关键帧。
- `assets/sources/`：原始生成动作图与参考图。
- `live2d/artwork/`：真实 PSD 草稿、24 层 PNG、原画和分层坐标。
- `live2d/motions/`：15 个动作曲线，参数绑定后才会实际驱动模型。
- `live2d/runtime/`：放置真实导出模型的位置，没有伪造的 `.moc3`。
- `tests/`：可重复的自动化单元测试。
- `reports/`：实测记录、图片校验值、四阶段预览图。
- `AGENTS.md`：给 Codex/Claude Code 等开发 Agent 的完整实施说明。
- `docs/LIVE2D_RIGGING.md`：模型师的绘制、绑定、导出和验收流程。
- `docs/WINDOWS_ACCEPTANCE.md`：真实桌面验证及性能比较步骤。

## 不应误解的限制

- 本环境为非 Windows、无 PySide6、无 Cubism Editor。没有实际运行 Windows GUI，也没有可宣称的 DWM 60 FPS 测量值。
- PNG 中的形象来自之前批准并生成的精灵图；它与第一张概念设定图存在少量造型差异。美术仅做可见像素分离，隐藏部位未完整补绘。PSD 在 Pillow 中验证，不等于已在 Cubism Editor 成功导入。
- 24 FPS 是素材的时间采样，不是显示器真实呈现 FPS；步态光流补间可能出现细节形变。不能用复制帧冒充新原画。
- `run` 暂时提高散步剪辑速度；`sit/study` 使用待机图和原学习道具；攀爬/下落/拖拽保留上游姿势。动作过渡、全身独立关节、严谨足底 IK、实际 Live2D 物理还需模型师和 Windows 开发验收。
- 当前遮挡为矩形近似，并沿用原项目主显示器 DPI 坐标换算；异 DPI 多屏、透明/圆角/特殊窗口、全屏游戏、任务栏位置、鼠标像素级命中和失效处理仍需实测。不是原生全系统桌面合成器。
- 现有 SDK 未被捆绑；可选 Live2D FBO 回读可能成为性能瓶颈，不能宣称其比 PNG 快。没有交付 `.cmo3` 或 `.moc3`，因为它们必须由真正的 Cubism 绑定和导出产生。

进一步操作请按照 `AGENTS.md` 及两份验收文档。正式发布前需确认原画与 Cubism SDK/第三方绑定的授权。
