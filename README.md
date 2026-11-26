# 👻 Ghostie Momo 桌宠（专属第一版原画 · 14天考研冲刺看板）

一款基于 **Python 3.12 + PySide6 + Win32 API** 开发的透明桌面陪伴宠物：**Ghostie Momo（幽灵斗篷团子）**。

![动作预览](assets/preview_poses.png)

## ✨ 核心亮点

1. **统一第一版原画形象（83 FPS 丝滑高刷 + 亚像素防卡顿）**
   - 完整保留设定图中的斜戴 `0-0` 幽灵兜帽团子形象，全部动作统一比例、无跳帧、无透底漏孔。
   - 采用 `2.5x` 预缩放 `QPixmap` 缓存、`Qt.PreciseTimer` (`12ms`) 与浮点亚像素渲染，即使慢速散步也顺滑流畅。
2. **丰富的第一版专属动作 & 慢节奏慵懒陪伴**
   - 支持正坐呼吸、慢悠悠散步、轻快小跑、扒边探头、侧坐发呆、安静看书、捧幽灵杯暖手、害羞捂脸、裹被睡懒觉、背面爬窗、拎起摇晃、自由落体 Q 弹缓冲与开心轻跳，并支持 6 款粉彩头饰换装。
   - 后台异步线程扫描 Windows 高分屏 DPI 与活动窗口边缘，支持沿着底部任务栏与各个可见窗口标题栏巡逻。
3. **点击即看「每日计划看板」（内置 14 天冲刺作息与跨零点机制）**
   - 左键轻点桌宠或双击桌面/托盘快捷方式即可唤出每日计划看板（[preview_plan_ui.png](assets/preview_plan_ui.png)）。
   - 支持 `00:00–02:59` 跨零点自动归属前一学习日、当前时间段任务高亮与桌面气泡提醒、多行文本批量导入、模板保存、每日进度统计与 Markdown 同步导出。

## 🚀 快速开始

```powershell
# 1. 创建虚拟环境并安装依赖
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt

# 2. 启动桌宠（推荐无控制台窗口启动）
.venv\Scripts\pythonw.exe main.py

# 3. 生成桌面 / 开始菜单快捷方式（可选）
.venv\Scripts\python.exe create_shortcuts.py
```

或直接双击根目录的 `启动桌宠.vbs` / `启动桌宠.bat`。

## 🧪 运行测试与预览图生成

```powershell
.venv\Scripts\python.exe verify_pet.py
```
