# Ghostie Momo V2 — Agent 工作指令（可以直接交给 Codex / Claude Code）

你在用户自己的公开仓库 `https://github.com/Flanahao/ghostie-momo-desktop-pet` 上工作。请先读取真实 checkout 和这个升级 ZIP 中的 `README_CN.md`、`docs/UPSTREAM_INTEGRATION.md`、`docs/LIVE2D_RIGGING.md`、`docs/WINDOWS_ACCEPTANCE.md`，以及 `assets/manifest.json`。
目标：保留已有考研学习计划和用户数据，让 Momo 具备真实连续动画、接触约束、自然的桌面遮挡与物理；最终采用正式 Live2D 模型与 Win32 原生交互宿主。不要把 60Hz 渲染目标误写为已经达到的 FPS。

## 第一阶段：验证和集成
1. 新建开发分支。记录 commit 和 Windows 环境，备份 data/，不要将私有用户数据提交仓库。
2. 运行 `python -m unittest discover -s tests -v`，安装真实上游依赖后运行 `tools/windows_smoke.py`。阅读已有 `reports/`，分清单元测试与 Windows 待测项。
3. 在原 checkout 启动 `run_momo_v2.py --repo <本地仓库> --perf`。修复任何 PySide6/Win32 真实兼容性错误；完成学习看板、托盘、快捷方式、换装、拖拽与数据回归。
4. 审核 `momo_v2/bridge.py` 对 `_on_tick`、`_on_surface_refresh`、`set_click_through`、`paintEvent` 的兼容方式。稳定后可将该模块迁入原仓库，用常规组合/依赖注入替换临时类桥，保留旧 PNG 后端与回退开关。
5. 不覆盖用户 data/，不要删掉现有 14 天计划、跨零点处理、看板、番茄钟和导出。

## 第二阶段：动画与原生融合
- 保持单调时钟、逻辑与显示解耦。先测 CPU/GPU/内存/DWM present；不要盲目提高 timer。
- `assets/frames/` 已统一位置与透明背景。进一步完善头部、脚底、臀部、手部、道具、帽子锚点；校准 gait stride 对世界坐标速度。审查补间帧的形变，保留原始四帧对照。制作真正的跑、坐、攀、被拎、落地过渡，不靠复制帧。
- `SetWinEventHook` 仅做事件通知，GUI 线程按合适频率取当前窗口真实 DWM bounds。优化矩形裁剪，验证真实 Z-order、窗口移动、隐藏与销毁。补充每显示器 DPI Awareness V2、异 DPI 逻辑坐标转换、任务栏事件、全屏隐藏与输入命中。透明穿透和 opacity 必须分开，禁止抢焦点。
- 补做动作状态机过渡、输入优先级、运动学/物理约束和抬脚/落脚，禁用可能抢夺焦点或误拦截正常应用的交互。
- 把运动和渲染分别测试。PNG 光流插帧与局部形变是 V2 Preview 的桥梁，不是完成的 Live2D rig。

## 第三阶段：真实 Live2D（需要 Cubism Editor/模型师）
1. 打开 `live2d/artwork/Momo_material_separation_DRAFT.psd`，按文档补绘隐藏部件、修整可见分割、重做可动眼/口、独立手脚和斗篷；确保角色不变。PSD 必须可被 Cubism 实际导入。
2. 在 Editor 完成 ArtMesh、变形器、参数、物理、遮罩、部件变体、接触锚点。使用 `live2d/parameter_contract.json` 和 15 个 `motion3.json` 作为动作设计起点。
3. 导出真实 `.cmo3`、`.moc3`、`.model3.json`、纹理、物理和动画项目。**禁止伪造二进制或使用无关官方样例替换 Momo。** 保存模型师制作说明和素材授权。
4. 实际加载模型后才能启用 `momo_v2/live2d_backend.py` 的实验路径。必要时重新设计 GPU 透明宿主，避免每帧 FBO 回读；实现真实模型的鼠标眼球追踪、眨眼混合、动作完成事件、配饰物理、参数叠加和特殊姿势。
5. 完成 Live2D + native host 整体绑定，移除不必要的贴纸变换，保留 PNG 回退。运行真实 Windows 测试、Viewer 视觉测试与长期稳定性测试。

## 第四阶段：验收与发布
按照 `docs/WINDOWS_ACCEPTANCE.md` 全部验收，提供原始和优化后同条件的实际帧率/帧时间/CPU/GPU/内存数据、屏幕录像和修改清单。若发现任何阻塞或模型未完成，标记未完成并记录明确原因。
实际达到验收标准后才发布正式 V2.0，打包已验证的源代码、完整模型、依赖安装脚本、版本锁定、测试与回退方案。不要声称尚未测试的模块已经通过；不要只写计划或 README，要实现并实际运行验证。
