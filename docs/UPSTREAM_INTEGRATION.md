# 上游接入说明

目标仓库：https://github.com/Flanahao/ghostie-momo-desktop-pet

已阅读上游 main 分支的 `main.py`、`pet_window.py`、`pet_renderer.py`、`window_tracker.py`。这是一份针对可见 API 的兼容适配，而非声称完整 clone 已完成。请在真实 checkout 中运行 `git rev-parse HEAD` 并记录版本。

- `main.py` 创建 `DailyPlanStore` / `PetProfileStore` / `DailyPlanWindow` / `DesktopPetWindow`，保留它以避免迁移学习数据。
- `pet_window.py` 在构造时实例化 `ChibiRenderer`，用 `paintEvent` 调用 `renderer.render(p, state, scale=...)`。`bridge.install` 先导入和替换这两个类，再加载 `main`。
- 旧画布 `CANVAS_SIZE=180`，`GROUND_Y=160`，中心 x=90。新帧 384×384，锚点 (192,345)，逻辑比例 0.445；按原来的坐标约定映射。
- 旧 `_on_surface_refresh` 依赖 1800ms 定时器和后台约 2 秒全局扫描。V2 保留后台扫描，用单个 HWND 查询跟随和 WinEvent 事件代替当前窗口的迟缓跟随。
- 原来 `set_click_through` 同时设置 0.55 不透明度。V2 只改变输入标志，保持全局 opacity=1。
- 在 `paintEvent` 对位于依附窗口上方的窗口矩形做裁剪。保留真实窗口的上边缘而不是绘制横条。
- 无法访问 Windows 的实际窗口层级，因此所有 Win32 逻辑要过 Windows 验收。没有捏造调用结果。
- 桥接层检查必要文件和关键方法是否存在。若上游接口变化，停止并根据 `AGENTS.md` 迁移，不应强行静默吞掉错误。
- 模型运行时需要用户真正导出的 `.model3.json` 和引用的所有文件；默认不开启。

上游公开源文件：
- https://github.com/Flanahao/ghostie-momo-desktop-pet/blob/main/main.py
- https://github.com/Flanahao/ghostie-momo-desktop-pet/blob/main/pet_window.py
- https://github.com/Flanahao/ghostie-momo-desktop-pet/blob/main/pet_renderer.py
- https://github.com/Flanahao/ghostie-momo-desktop-pet/blob/main/window_tracker.py
