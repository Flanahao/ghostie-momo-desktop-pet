# 👻 Ghostie Momo 桌宠（V2 Preview · 14天考研冲刺看板）

一款基于 **Python 3.12 + PySide6 + Win32 原生集成 + Live2D/2.5D 运动曲线** 开发的透明桌面陪伴宠物：**Ghostie Momo（幽灵斗篷团子）**。

![V2 形象与动作预览](reports/v2_visual_check.png)

## ✨ V2 Preview 核心升级

1. **连续动画与统一第一版幽灵斗篷造型**
   - 统一保留第一版 `0-0` 幽灵兜帽萌系形象，修复 `peek` / `mug` / `shy` 动作冻结及角色风格混用问题；支持 `eat` / `happy` 持续循环与步态距离校准，自适应待机降频（`~23.4 FPS` / 单核 CPU `~3.5%`）与行走丝滑切换（`~61.8 FPS`）。
   - 支持 **四种后端自由切换**（托盘 `🎭 渲染引擎` 或命令行 `--backend`）：
     - `v2`（默认）：V2 连续帧动画与自适应呼吸
     - `rig`：28 层分拆底漆 `Momo_rig_ready_v2.psd` + 15 组 Cubism `.motion3.json` 实时参数化 2.5D 引擎（支持鼠标追踪、自然眨眼与物理阻尼）
     - `v1`：V1 经典 4 帧渲染回退
     - `live2d`：验证通过的 `live2d-py 1.1.1` OpenGL 3.3 FBO 正式模型加载通道（等待 Cubism Editor 导出 `.moc3` 后通过 `--live2d-model` 直接接入）
2. **Windows 原生桌面深度融合 (`momo_v2/win_native.py`)**
   - **高速依附跟随**：`SetWinEventHook` 监听前景切换、窗口移动、隐藏、销毁与最小化，300px 快速拖窗不掉落（平均跟随延迟 `27.26 ms`），宿主最小化立即自由落体。
   - **跨进程 Z-order 遮挡裁剪**：检测上方真实窗口矩形并通过 `QRegion` 自动镂空遮挡区。
   - **DPI / 任务栏 / 全屏 / 防抢焦点**：`Per-Monitor DPI Awareness V2`、`WS_EX_NOACTIVATE` 防抢焦点、鼠标穿透（`WS_EX_TRANSPARENT`）与 `💎 透明度` 调节完全解耦。
3. **完整保留 14 天考研冲刺「每日计划看板」**
   - 左键点击桌宠或双击快捷方式唤出看板（[preview_plan_ui.png](assets/preview_plan_ui.png)），完整保留 `00:00–02:59` 跨零点学习日归属、当前时段高亮提醒、批量文本导入、模板保存、番茄钟与 Markdown 同步导出。

## 🚀 快速开始

```powershell
# 1. 创建虚拟环境并安装完整依赖（含 live2d-py / PyOpenGL / numpy）
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt

# 2. 启动桌宠（推荐无控制台窗口启动并记录性能遥测）
.venv\Scripts\pythonw.exe main.py --perf

# 3. 切换渲染后端 / 步态模式（可选）
.venv\Scripts\python.exe main.py --backend rig --perf
.venv\Scripts\python.exe main.py --walk keys

# 4. 生成桌面 / 开始菜单 / 任务栏快捷方式
.venv\Scripts\python.exe create_shortcuts.py
```

或使用根目录启动器：`启动桌宠.vbs`、`启动桌宠.bat`、`start_v2.ps1`、`START_V2.bat`。

## 🧪 测试与验收报告

```powershell
# 单元测试（32 项，含 V2 曲线、DPI、PSD 校验与防伪造模型校验）
.venv\Scripts\python.exe -m unittest discover -s tests -v

# 计划系统、DPI 与渲染基准回归
.venv\Scripts\python.exe verify_pet.py

# 实机 Windows GUI 集成与 A/B 性能对比验收
.venv\Scripts\python.exe tools\windows_acceptance_suite.py
```

详细测试结果、V1/V2 性能对比表与当前 Cubism `.moc3` 待完成说明见：[WINDOWS_ACCEPTANCE_REPORT.md](reports/WINDOWS_ACCEPTANCE_REPORT.md)。
