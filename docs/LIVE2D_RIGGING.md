# Momo · Cubism 模型制作说明

**当前状态：24 层 PSD 可见像素拆分草稿 + 参数/动作设计；并非已完成绑定的模型。**
本包 PSD 与 PNG 合成已在 Pillow 校验。没有在 Cubism Editor 执行导入或导出。
正式模型必须由能够使用 Cubism Editor 的美术/模型师完成下列任务。

## 1. 角色锁定

使用 `assets/sources/00_master_reference.png` 的转面图、`live2d/artwork/front_reference.png` 和原始动作图作为角色美术依据。保留灰色短发、弯曲呆毛、暖棕大眼睛、白色幽灵兜帽、灰蝴蝶结、绒球、幽灵拖鞋。角色像软软的毛毯团子；不要擅自更改发色、眼色、服装、头身比和神态。

## 2. 补绘与分层

打开 `live2d/artwork/Momo_material_separation_DRAFT.psd`。`layers/` 有同画布位置的 PNG，`layers.json` 有可见范围与草拟关节点。
当前切分只保证静止画面所有可见像素完整重建，不保证边界语义精确、动起来不漏底。不能直接用这 24 层当成最终原画。
逐层人工修边，扩充隐藏部分：

- 后发、脸底、前发至少三片；露出的完整脸皮必须能支持头部旋转。
- 左右眼分别拆白眼球、虹膜、瞳孔、高光、上眼睑、下眼睑、睫毛；必须补绘被刘海覆盖的部分。
- 嘴拆成闭合、张口、咀嚼形态；脸颊红晕独立半透明。
- 呆毛补绘根部，兜帽分前沿与后部、内里、左右褶皱；帽子后方不能留空洞。
- 双臂和双腿分别绘制可见及遮挡段，袖口内侧补绘，确保关节有重叠；左右脚各自贴地。
- 斗篷前摆、后摆和内衬；蝴蝶结左右片、结心、幽灵挂件、两根绳和绒球独立。
- 增加真实坐下、趴睡、背面攀爬、被拎起、抱杯、书、饭团等部件/变体。复杂转面允许多个子模型/切换变体，不要求单一正面模型硬扭到背面。
- 每个 ArtMesh 保留足够的内部像素和 6–12px 以上重叠作为起始建议，具体按形变范围调整；不把透明缺口当做美术。

## 3. 导入和绑定

在 Cubism Editor 打开经过修边补绘的 PSD；确认每个部件只有一层合成素材、层名唯一。
创建模型后先建立根变形器，再建立身体、头、前后发、眼、嘴、斗篷、腿、袖子和配饰的嵌套旋转/曲面变形器。
依据 `parameter_contract.json` 建立标准与自定义参数，所有自定义 ID 都要真实绑定网格或部件透明度。参数组和动作分层相互独立，避免一条动作重置另一条。
建议先验证 `ParamAngleX/Y/Z`、眼睛开合/视线、嘴、呼吸，再做腿部和斗篷。关键位置都在 Editor 中检查最小、默认、最大值。
行走时固定支撑脚世界锚点、抬脚时移动另一只脚；窗口攀爬时手与边缘位置由 native host 的约束提供，而不是模型自己猜测窗口位置。

### 物理

为呆毛、斗篷、蝴蝶结与绒球配置 Physics：头/身角度驱动，摆动物理的输出限制在参数范围内；严禁配饰脱离绑定点。设置拖拽、松开和落地的复合动作。可适当引入独立前后摆参数，但同步更新契约和所有曲线。

### 动作

`motions/` 含 Idle、Blink、Walk、Run、Sleep、Peek、Happy、Shy、Eat、Mug、Study、Climb、Drag、Fall、Land 共 15 组 `motion3.json`。结构与范围已自动校验，视觉结果必须用最终绑定模型调校。
在 Cubism Editor/Viewer 中为动作曲线赋予对应的参数驱动。需要用实际 ArtMesh 变形和部件透明度验证，不能只有参数名。

## 4. 导出

1. 保存正式 `.cmo3` 工程、分层 PSD 和动画工程（如 `.can3`）。
2. 使用 Cubism Editor 的嵌入用数据导出，得到真实 `.moc3`、`.model3.json`、纹理、物理 JSON，保留目录结构。
3. 将完整导出文件夹放到 `live2d/runtime/Momo/`。如果最终 rig 中确认存在并绑定了曲线所用的参数，可以运行：

```powershell
.\.venv\Scripts\python.exe tools\bind_motions.py live2d\runtime\Momo\Momo.model3.json --confirm-bound
```

脚本备份原模型设置并注册动作组，但**不创建或修改 ArtMesh、moc3、物理或绑定**。
将 `live2d/runtime/momo_binding.example.json` 复制为导出模型同级的 `momo_binding.json`，根据真实模型画布校准 `render_rect_logical`。其中画布逻辑坐标与原桌宠画布 180×180 一致，脚底应落在 y=160。

安装和尝试可选桥：

```powershell
.\setup.ps1 -Repo "D:\你的路径\ghostie-momo-desktop-pet" -WithLive2D
.\start_v2.ps1 -Live2DModel "live2d\runtime\Momo\Momo.model3.json" -Perf
```

仅使用可信、自己导出的模型。当前加载器仅做文件引用、Magic 等基础校验，不保证任意二进制安全或可被 Cubism 解析。
实际运行时只启用存在动作组的模型动作；无模型、加载出错、未绑定组、攀爬/拖拽/探头/下落或有原生帽子时走 PNG/上游后端。这不是完整最终 Live2D 交互实现。先用 `tools/windows_smoke.py` 跑实测。
FBO → QImage 回读是兼容路线，性能通过验收后才启用；如回读耗时过大，研究 GPU 直接输出或合适的原生透明窗口合成，禁止以 83FPS 定时器替代实测。

## 官方参考

- PSD 分离：https://docs.live2d.com/en/cubism-editor-manual/divide-the-material/
- PSD 导入：https://docs.live2d.com/en/cubism-editor-manual/psd-import/
- 工程/导出格式：https://docs.live2d.com/en/cubism-editor-manual/file-type-and-extension/
- 嵌入用模型导出：https://docs.live2d.com/en/cubism-editor-manual/export-moc3-motion3-files/
- 第三方 Python SDK：https://github.com/EasyLive2D/live2d-py

Live2D Cubism 是独立软件/SDK。请在安装或公开发布时阅读其许可和第三方绑定的授权；本包不附带 Cubism Core、Editor 或第三方示例模型。
