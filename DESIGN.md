# Design

## Source of truth
- Status: Active
- Last refreshed: 2026-07-22
- Primary product surfaces: 项目首页、BLE 扫描与设备列表、连接终端、项目配置与系统弹窗。
- Evidence reviewed: `main.py` 中的 PySide6 页面结构、控件对象名、布局尺寸及 `MainWindow.apply_styles()`；仓库内未发现既有品牌资产、设计稿或截图基线。

## Brand
- Product identity: 应用名称固定为“BLE上位机-下品灵器-南北绿豆-{版本号}”，以猫咪图作为 Windows EXE、任务栏和窗口图标。
- Personality: 专业、克制、精密，接近现代开发工具与硬件控制台，而不是消费级娱乐应用。
- Trust signals: 清晰连接状态、高对比数据、稳定操作反馈、危险操作与主操作明显区分。
- Avoid: 大面积高饱和蓝绿、纯白输入框、厚重实色卡片、过量阴影、霓虹发光和低对比灰字。

## Product goals
- Goals: 在深色模式下提升层次、可读性和高级感；所有按钮提供明确的 hover、pressed、focus 和 disabled 反馈；保持现有 BLE 工作流不变。
- Non-goals: 不重构信息架构，不引入图标库或第三方主题依赖，不改变 BLE 协议与业务行为。
- Success signals: 主次操作一眼可辨；长时间使用不刺眼；鼠标和键盘触发按钮时均有即时高亮；关键页面在 1180×780 下无拥挤或截断。

## Personas and jobs
- Primary personas: 固件工程师、测试工程师、产线或实验室调试人员。
- User jobs: 快速选择项目、扫描设备、识别配对与连接状态、连接设备并发送/观察数据。
- Key contexts of use: Windows 桌面、实验室环境、长时间运行、信息密度较高。

## Information architecture
- Primary navigation: 首页项目列表 → 设备扫描列表 → 连接终端；顶部按钮承担返回和设备操作。
- Core routes/screens: HomePage、ScanPage、TerminalPage、ProjectDialog、Passkey/系统消息弹窗。
- Content hierarchy: 页面标题与当前设备 > 主要操作 > 状态说明 > 数据/列表 > 文件路径与辅助提示。

## Design principles
- Principle 1: 用明度、细边框和间距建立层级，避免依赖大块饱和色。
- Principle 2: 主操作使用单一紫蓝强调色，成功/活动用青绿色，危险操作用克制的红色。
- Tradeoffs: 保持原生 Qt 控件和轻量 QSS，接受不使用复杂阴影与动画，以换取稳定打包和低资源占用。

## Visual language
- Color: 石墨黑背景 `#070B14`；表面 `#0D1422`/`#111B2E`；边框 `#22304A`；主色 `#7C6CF2`；活动色 `#2DD4BF`；危险色 `#F87171`；正文 `#F4F7FB`；次级文字 `#9AA8BC`。
- Typography: Microsoft YaHei UI；标题 28/700，分区 19–20/700，正文 13–14/500，日志使用 Consolas。
- Spacing/layout rhythm: 4px 基础节奏；页面 24–36px，卡片 16–28px，控件间距 8–12px。
- Shape/radius/elevation: 页面卡片 16px，行卡片 12px，按钮 9px，输入框 10px；使用 1px 冷色边框和顶部高光模拟轻量层次。
- Motion: 除一次性启动视频外不做持续动画；启动视频仅在应用打开时播放并锁定页面，按钮点击后保留约 180ms 高亮反馈。
- Imagery/iconography: 应用身份统一使用 assets/OIP.webp 衍生的多尺寸 assets/app_icon.ico；界面操作仍依靠文字、颜色和状态标签，不额外引入图标库。

## Components
- Existing components to reuse: `card`、`rowCard`、`accentButton`、`secondaryButton`、`dangerButton`、compact 属性、标题/提示标签、输入控件与滚动区。
- New/changed components: 全局按钮点击闪烁反馈；统一深色输入框、下拉列表、滚动条、复选框、对话框按钮和焦点环；统一窗口标题、应用元数据与猫咪图标。
- Startup animation: 启动视频占满整个应用内容区且播放完成前不可操作；未配置或输入 `haqi` 时播放开头 5 秒，输入 `hajimi` 时播放开头 0.5 秒。视频缺失、无法解码或播放超时必须自动进入首页，不能永久锁住应用。
- Startup animation control: 首页“哈气”按钮紧邻“导出项目配置”右侧，复用 secondary 按钮与深色输入弹窗；设置写入项目配置，随项目配置导出和导入。
- Variants and states: primary/secondary/danger/timer-active；default/hover/pressed/focus/disabled/clickFlash。
- Token/component ownership: 色板和组件状态集中在 `MainWindow.apply_styles()`；瞬时交互反馈由应用级按钮事件过滤器负责。
- Exclusive device operation: Connecting and pairing use amber busy buttons and temporarily disable every device-row action to prevent concurrent operations.
- Terminal disconnect actions: “断开”位于“配对”左侧，仅断开 BLE 并保留终端页与日志；“断开并返回”继续用于断开后返回设备列表。断开完成后禁用收发并启用“重连”。
- Device list connection actions: 配对状态与 GATT 数据连接状态分开表达。列表配对成功后自动建立数据连接但保留列表页；连接成功的设备显示禁用的“连接”、可用的“进入”和“断开连接”，点击“进入”才打开终端页。已配对设备断开并返回后保留“进入”，用于查看原终端并执行“重连”；取消配对后立即恢复“配对”并清除该终端入口。

## Accessibility
- Primary action text: Use white text in default, hover, pressed, focus, and click-highlight states.
- Compact button focus: Fixed-size command buttons keep compact padding so labels are never clipped.
- Transfer log formatting: One global timestamp/HEX/UTF-8 control group sits beside send mode and applies immediately to every TX and RX log; export stores it once and import restores it. Timestamps use vivid cyan and dual-format separators use vivid magenta.
- Target standard: 以 WCAG AA 对比度为目标，关键正文与背景保持高对比。
- Keyboard/focus behavior: 所有按钮和输入控件显示紫蓝焦点边框；Space/Enter 激活按钮同样触发高亮。
- Contrast/readability: 禁止白底输入框；禁用态仍可读但明显降权；危险色不只靠文字表达。
- Screen-reader semantics: 保留原有原生 Qt 控件语义和可聚焦行为。
- Reduced motion and sensory considerations: 点击反馈仅颜色变化、持续时间短，不使用闪烁动画或位移。

## Responsive behavior
- Supported breakpoints/devices: Windows 桌面，基准窗口 1180×780，允许缩放。
- Layout adaptations: 继续使用 Qt layout 与 splitter；顶部操作保持紧凑，内容区自适应。
- Touch/hover differences: 桌面优先；hover 增强层级，但 pressed/focus 在无 hover 时仍可识别。

## Interaction states
- Loading: 连接/配对时目标按钮显示“正在连接...”或“正在配对...”，使用琥珀色强调，并临时锁定全部设备行操作。
- Startup loading: 窗口首次显示即进入全页视频遮罩，实际开始播放后按配置计时 0.5 秒或 5 秒，结束后一次性切换到首页。
- Empty: 空列表使用低强调提示，居中显示。
- Error: 红色危险语义与系统弹窗，错误文字保持高对比。
- Success: 青绿色状态与正常主按钮，不使用大面积成功色。
- Disabled: 深灰背景、低饱和文字、保留边框轮廓。
- Offline/slow network, if applicable: BLE 超时继续由现有状态与错误回调表达。

## Content voice
- Tone: 简洁、明确、工程化。
- Terminology: 统一使用“扫描”“连接”“配对”“删除配对”“断开连接”“Passkey”。
- Microcopy rules: 按钮使用动词；状态说明当前动作和下一步；错误保留可诊断细节。

## Implementation constraints
- Framework/styling system: Python 3、PySide6、单文件 `main.py`、Qt Style Sheet。
- Design-token constraints: 不引入新依赖；颜色集中维护，避免页面内联颜色。
- Performance constraints: 点击反馈只更新单个按钮属性；启动媒体与两个单次定时器仅在启动阶段工作，结束或关闭窗口时必须停止，不增加常驻背景动画。
- Compatibility constraints: Windows 11/Qt Fusion 风格、PyInstaller 单文件打包、中文字体回退；版本只在 main.py 的 APP_VERSION 定义，窗口标题和 EXE 名称由其派生。
- Test/screenshot expectations: 单元测试覆盖按钮反馈、应用名称、版本和窗口图标；以首页、扫描页和终端页离屏截图进行视觉检查。

## Open questions
- [ ] 暂无正式品牌色或 logo；未来若提供品牌资产，需要重新校准主色和标题区域。
