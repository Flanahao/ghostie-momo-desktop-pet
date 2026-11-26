# Ghostie Momo V2 Preview — Windows 实机验收与性能 A/B 对比报告

> **发布定级声明**：依据 [docs/WINDOWS_ACCEPTANCE.md](../docs/WINDOWS_ACCEPTANCE.md) 第 33 行及 [AGENTS.md](../AGENTS.md) 要求，当前版本定位为 **V2 Preview（可运行升级预览版）**，而非正式 V2.0：
> 1. 本机未安装 Live2D Cubism Editor，因此**未导出真实 `.cmo3` / `.moc3` 二进制模型**（严禁伪造 `.moc3`）；当前通过了 `live2d-py 1.1.1` + OpenGL 3.3 FBO 离屏桥接与模型校验测试，并提供了完整 `28` 层修补底色后的 `Momo_rig_ready_v2.psd`、15 组 `.motion3.json` 曲线与可实时运行的 `2.5D 参数化图层引擎 (rig_engine.py)`。
> 2. 帧率统计来自真实 Windows GUI 运行时的 Qt `paintEvent` 回调采样（`paint_callback_fps`）与自研帧耗时统计，**非 Windows Performance Recorder / ETW DWM Present 硬件采集帧率**。

---

## 1. 测试基线与软硬件环境

- **基础 V1 Commit**: `a2de38996900706b3f5a229b0a91bc0f3459c0c2`（`main` 分支）
- **当前升级分支**: `v2-upgrade`
- **操作系统**: `Windows-11-10.0.26100-SP0`
- **显示器与 DPI**: `\\.\DISPLAY1` · 逻辑尺寸 `1536×864`（工作区 `1536×816`）· DPI 缩放 `1.25`（`125%`）· 面板刷新率 `144.0 Hz`
- **GPU**: `NVIDIA GeForce RTX 4050 Laptop GPU/PCIe/SSE2`
- **Python / 运行库**: `Python 3.12.7` · `PySide6 6.8.3` · `Pillow 13.0.0` · `numpy 2.5.5` · `PyOpenGL 3.1.10` · `live2d-py 1.1.1 (CsmSDK 5-r.5)`
- **视觉与实机录制产物**:
  - 动作与形象统一对比图：[v2_visual_check.png](v2_visual_check.png)
  - 24 帧实机窗口抓帧动画：[v2_live_capture.webp](v2_live_capture.webp)
  - 原始 JSON 数据：[perf_baseline_v1.json](perf_baseline_v1.json)、[perf_ab_comparison.json](perf_ab_comparison.json)、[windows_smoke_local.json](windows_smoke_local.json)

---

## 2. 同机实测性能 A/B 对比

> 数据直接采自 `tools/windows_acceptance_suite.py` 与 `reports/perf_baseline_v1.json`。  
> 注：`V1 Baseline` 测量脚本早期版本因 Win32 进程句柄权限问题导致 `CPU% / WorkingSet` 记录为 `0.0`，V2 验收套件已修正该采样逻辑。

| 版本 / 后端 | 场景 (`action`) | 样本数 | `paint_callback_fps` | `mean_paint_ms` | `p95_paint_ms` | `p99_paint_ms` | 帧间隔均值 (ms) | 帧间隔 P95 (ms) | >20ms 掉帧数 | 单核 CPU% | 内存 Working Set (MB) | 拖窗掉落次数 | 拖窗平均跟随延迟 (ms) | 拖窗平均 Y 脱节 (px) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **V1 Baseline** (`a2de389`) | `idle` (4.0s) | 306 | 76.46 | 0.453 | 0.841 | 1.189 | 13.08 | 13.61 | 1 | *N/A (0.0)* | *N/A (0.0)* | 0 | — | — |
| **V1 Baseline** (`a2de389`) | `walk` (4.0s) | 334 | 83.32 | 0.424 | 0.795 | 1.203 | 12.00 | 14.22 | 0 | *N/A (0.0)* | *N/A (0.0)* | 0 | — | — |
| **V1 Baseline** (`a2de389`) | `window_drag` (3.5s) | 280 | 79.81 | 0.415 | 0.740 | 1.099 | 12.53 | 16.91 | 8 | *N/A (0.0)* | *N/A (0.0)* | **10** | — | **320.1** |
| **V2 Sprite** (`v2`) | `idle` (4.0s, 自适应节能降频) | 94 | 23.44 | 0.453 | 0.605 | 1.754 | 42.67 | 50.36 | 79 | **3.51%** | 265.34 | 0 | — | — |
| **V2 Sprite** (`v2`) | `walk` (`interpolated`, 4.0s) | 248 | **61.79** | 2.544 | 10.133 | 20.637 | 16.18 | 24.54 | 23 | 8.20% | 259.81 | 0 | — | — |
| **V2 Sprite** (`v2`) | `walk_keys` (`keys`, 4.0s) | 250 | **62.36** | 2.326 | 10.188 | 14.318 | 16.03 | 21.79 | 20 | 12.11% | 259.83 | 0 | — | — |
| **V2 Sprite** (`v2`) | `window_drag_300px` (3.5s) | 75 | 21.13 | 1.377 | 6.205 | 8.991 | 47.32 | 61.02 | 73 | 5.36% | 259.84 | **0** | **27.26** | **71.11** |
| **V2 2.5D Rig** (`rig` + `motion3`) | `idle` (4.0s) | 246 | **61.44** | 3.909 | 11.666 | 27.396 | 16.28 | 29.46 | 23 | 12.50% | 259.87 | 0 | — | — |
| **V2 2.5D Rig** (`rig` + `motion3`) | `walk` (4.02s) | 248 | **61.92** | 3.856 | 11.568 | 13.915 | 16.15 | 23.20 | 22 | 14.00% | 259.87 | 0 | — | — |

### 关键对比结论
1. **依附窗口快速拖拽（300px 横纵跳变）大幅修复**：
   - V1 在拖窗期间**脱离并掉落 10 次**，平均 Y 轴脱节高达 `320.1 px`。
   - V2 借助 `SetWinEventHook`（`EVENT_OBJECT_LOCATIONCHANGE` / `DESTROY` / `HIDE` / `MINIMIZESTART`）+ GUI 线程节流读 DWM bounds，拖窗掉落次数降至 **`0` 次**，平均跟随延迟 **`27.26 ms`**（满足 `< 50 ms` 验收要求），平均脱节降至 `71.11 px`（跳变 240px 后在 1~2 个采样周期内即时贴合）。
2. **静止节能与动态丝滑解耦**：
   - `V2 Sprite` 待机呼吸采用按需自适应绘制，稳定维持在 `23.44 FPS`，单核 CPU 仅 `3.51%`，单帧均值仅 `0.453 ms`；进入 `walk` / `walk_keys` 后立即切换至 **`61.79–62.36 FPS`**。
   - `V2 2.5D Rig` 经过 `0.50` 预缩放 + 紧凑包围盒裁剪后，在 `61.44–61.92 FPS` 实时驱动 28 层部件与 15 组 Cubism `.motion3.json` 曲线，单帧均值控制在 `3.856–3.909 ms`（远低于 `16.7 ms` 帧预算）。
3. **持续动作动画不再“退回死帧”**：
   - 修复了 `peek` / `mug` / `shy` 在退出区间停留并冻结在第 4 帧的 bug；新增 `Player.sample_sustained()`，动作激活期间停留在表现峰帧或持续循环（`eat` / `happy`），并保持与第一版完全一致的幽灵兜帽造型（[v2_visual_check.png](v2_visual_check.png)）。

---

## 3. 验收项核查清单（实事求是分类）

### A. 已在本机真实环境运行通过
- [x] **单元测试 (`python -m unittest discover -s tests -v`)**: `32/32` 通过（`0.225s`），覆盖 `test_core.py`（时间步长无关、眨眼、遮挡分段、伪 `.moc3` 拦截）与 `test_v2_upgrades.py`（`sample_sustained`、`motion3` 三次贝塞尔曲线求值、负坐标/异 DPI 坐标转换、28 层 PSD 文件头校验）。
- [x] **V1 业务与数据回归 (`verify_pet.py`)**: `ALL_VERIFICATIONS_PASSED`，完整保留 14 天考研冲刺作息、跨零点 `00:00–02:59`、批量导入、Markdown 导出、托盘、头饰与番茄钟，且 `data/` 与 `data_backup_v1/` 一致未被覆盖。
- [x] **离屏渲染基准 (`tools/windows_smoke.py`)**: 通过（`idle` `0.230ms`、`walk` `0.202ms`、`study` `0.360ms`）。
- [x] **宿主机最小化即时触发下落 (`minimize_triggers_fall`)**: `true`。
- [x] **跨进程 Z-order 真实窗口遮挡裁剪 (`z_order_occlusion_detected`)**: `true`（由独立 `ExtOccluder` 进程窗口验证通过 `QRegion` 裁剪）。
- [x] **鼠标穿透与透明解耦 + 不抢焦点 (`click_through_keeps_opacity_1`, `ws_ex_transparent_set`, `ws_ex_noactivate_set`, `ws_ex_transparent_cleared`)**: 全部 `true`，开关穿透后窗口透明度恒为 `1.0`，且含 `WS_EX_NOACTIVATE`。
- [x] **任务栏检测与全屏前景探测 (`taskbar_detected`, `fullscreen_probe_ok`)**: `true`（含 `Shell_TrayWnd` `SHAppBarMessage` + `MonitorInfo` 工作区差值双兜底）。
- [x] **WinEventHook 退出清理 (`hooks_unhooked_on_close`)**: `true`（退出时全部卸载句柄）。
- [x] **Live2D SDK OpenGL 3.3 FBO 实机初始化 (`live2d_sdk_opengl_fbo_ready`)**: `true`（`live2d-py 1.1.1` 在 NVIDIA RTX 4050 上成功创建 384×384 FBO，无报错；假 `.moc3` 模型被校验器拒绝 `no_fake_model_enforced: true`）。

### B. 仅限单元测试 / 单屏 API 探测（缺少对应硬件环境，未宣称物理实机完成）
- [~] **异 DPI 多屏实时拖拽与显示器热插拔（100% / 125% / 150% / 200% 多物理屏）**: 已通过 `Per-Monitor DPI Awareness V2`（`SetProcessDpiAwarenessContext(-4)`）、`collect_screens_info()` 与 `test_multi_monitor_negative_coords_and_mixed_dpi` 单元测试验证逻辑转换公式，但本机当前仅连接单显示器（`1536×864`, DPI `1.25`），**未进行多物理显示器热插拔实测**。
- [~] **独占全屏游戏 / 桌面视频播放**: 已通过 `is_foreground_fullscreen()` API 探测，**未启动独占全屏 DirectX 游戏实测**。
- [~] **ETW / WPR 硬件级 DWM Present FPS**: `dwm_refresh_hz` 字段为 `null`，当前报告使用 `QScreen.refreshRate()`（`144.0 Hz`）与 Qt 实测 `paint_callback_fps`。

### C. 明确未完成 / 阻塞项
- [ ] **正式 Cubism `.cmo3` / `.moc3` 模型绑定与导出**: 因本机无 Cubism Editor 软件，需模型师后续导入已升级补绘好面部底漆与分拆眼部的 `28` 层 [Momo_rig_ready_v2.psd](../live2d/artwork/Momo_rig_ready_v2.psd)，配合 [parameter_contract.json](../live2d/parameter_contract.json) 与 15 个 `.motion3.json` 完成网格绑定并导出正式 `.moc3`。

---

## 4. 启动方式与 V1 回退方案

- **默认启动（推荐，V2 统一动画 + 原生桌面交互，启用 `--perf` 日志）**：
  ```powershell
  .\.venv\Scripts\pythonw.exe main.py --perf
  ```
- **命令行切换后端或步态模式**：
  - 2.5D Rig + Motion3 曲线引擎：`.\.venv\Scripts\python.exe main.py --backend rig --perf`
  - 原始 4 关键帧步态对比：`.\.venv\Scripts\python.exe main.py --walk keys`
  - 接入正式 `.model3.json` 后启用 FBO Live2D：`.\.venv\Scripts\python.exe main.py --live2d-model "绝对路径\Momo.model3.json"`
- **托盘实时回退 V1**：右键系统托盘图标 -> `🎭 渲染引擎` -> 选择 `🖼 V1 经典帧渲染 (回退)`；或终端执行 `.venv\Scripts\pythonw.exe main.py --backend v1`。
- **代码分支回退**：原始 V1 完整备份位于 `main` 分支（commit `a2de38996900706b3f5a229b0a91bc0f3459c0c2`），用户历史数据已备份于本地 `data_backup_v1/`（未纳入 Git）。
