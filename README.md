# MADE90 无线灯效工作台

Windows 桌面灯控。按键热区和系统播放声音的中心扩散可以叠加，顶部灯带跟随键区。面板、命令行和渲染器使用同一份配置。

## 下载和安装

[下载最新版 Windows x64 ZIP](https://github.com/Yaolo86/made90-lighting-studio/releases/latest)。请在 Releases 的 Assets 里选择带 Windows-x64 的压缩包。完整解压后，双击 **MADE90-Panel.exe** 就能调灯。普通用户无需安装 Python。面板使用 Microsoft Edge WebView2 Runtime。

**已验证的硬件**是 MelGeek 蜜氪 MADE90 PW-2.4G 加配对的 2.4G USB 接收器（VID 3854、PID 0303）。Windows 11 x64 实机通过。Windows 10 x64 尚未实测。仅此无线接口经过验证。程序内置 MADE90 的 298 个灯位，首次运行可直接使用。如果 Hive 已缓存设备布局，优先读取该布局。Hive 仍可配置宏和键位，开启 Hive 的同步灯效时本程序让出灯控。

**长期使用与登录自启**　双击压缩包中的 **Install-or-Update.cmd**。它会安装到当前用户的本地 Programs 目录，将面板及「Check for updates」加入开始菜单，并在 Windows 登录时自动启动后台灯控。无需管理员权限。便携模式本身不会注册自启动。可在 Windows「启动应用」里关闭；也可执行安装脚本时加 -NoStartup 移除本软件的启动快捷方式。

**自启动开关**　在面板左下角的「开机自启动」查看当前状态，点击即可开启或关闭。开启后 Windows 登录时在后台运行灯控。关闭后当前灯效继续工作。开关独立于灯效方案，升级时沿用。如果 Windows 在「启动应用」中禁用了此项，可点旁边的系统设置入口恢复。便携版手动开启时，请保留解压后的程序目录。

**后续补丁**　在开始菜单的 MADE90 Lighting Studio 文件夹运行 **Check for updates**，或解压新版后再运行 Install-or-Update.cmd。更新器从此仓库的最新正式 Release 取包、核对 GitHub 的 SHA-256 摘要，再切换到新版。当前为整包升级。灯效设置与个人方案独立保存在本地应用数据目录，升级时沿用。当前发布未经代码签名。

![MADE90 灯效工作台，实时键位预览与渐变编辑器](https://raw.githubusercontent.com/Yaolo86/made90-lighting-studio/v1.0.0/docs/panel.png)

## 怎么调灯

默认配色从纯白亮心 `#FFFFFF` 渐变到蓝色外缘 `#002AFF`。首次运行或恢复默认时生效，升级会沿用已保存的个人配色。

1. 默认「实时同步」显示真实键盘已应答的键区与顶部灯带。在「效果试播」中点击键帽或模拟节拍，可以在屏幕上试色。
2. 在「灯光与配色」点击色带添加色标，拖动调位置、双击换色，也可以输入 HEX。选中色标后左右键移动 1%，Shift 加方向键移动 10%，Delete 删除。支持 2–8 个色标。顶部灯带有独立亮度，可以调暗或关闭。
3. 在「指尖热区」调速度、范围，或选择经典暖黄到橙红的配色。按哪颗键就从哪颗晕开。
   指尖、鼠标和音乐各有独立亮度，三种效果可以叠加。
4. 「音乐律动」默认中心扩散，轻声聚在中心、强音向外铺开。选「三频分区」后，左、中、右分别响应低、中、高频。播放设备使用 Windows 默认输出。两种音乐模式都可以同时显示按键热区。
5. 在「我的方案」输入名称并保存，可一键切回整套配色和参数。关闭面板后灯光继续运行。使用 Stop.cmd 或运行 MADE90-Lighting.exe --stop 交还控制。

### 鼠标联动

![鼠标联动设置页与右侧矩形渐变试播](https://raw.githubusercontent.com/Yaolo86/made90-lighting-studio/v1.2.1/docs/mouse-settings.png)

在侧栏打开 **鼠标联动**。默认使用键盘右侧的矩形渐变，同一列上下同亮。也可以选择圆形热区、把亮心换到左侧、指定只响应鼠标左键或右键。顶部灯带有单独的鼠标联动开关。

在同一页调节范围、消退速度和亮度。选择「独立配色」可分别设置亮心与外缘颜色。使用「效果试播 → 模拟点击」可在未连接键盘时查看效果；切回「实时同步」即可看键盘已确认的画面。旧版配置会自动沿用原先的范围和速度。

## 构建和测试

安装 64 位 Python 3.12，在虚拟环境中运行 build.cmd，三个可执行文件生成在 dist 目录。执行 python -m unittest discover -s tests 验证设置兼容性、色表和帧接口。通常还需要用实体键盘验证键位、音频设备、灯带方向和无线响应。

## 本地接口 v1

made90ctl.exe 可单独从 PowerShell、Python 或具有命令行工具的 AI 调用。没有网络监听端口。JSON 字段名、范围和类型可从 schema 命令发现。成功时 stdout 返回 version、ok 和 data；设置验证失败时退出码为 1，返回 ok=false 和 error。命令行语法错误由 argparse 返回退出码 2。

| 命令 | data 内容 |
| --- | --- |
| get | 当前设置，包含渐变色标、暖色选项及亮度、范围、速度与灵敏度等参数 |
| set - | 从标准输入读取 UTF-8 JSON 对象，验证通过后原子合并，再返回完整设置 |
| profile list / save 名称 / apply 名称 / delete 名称 | 列出、保存、应用或删除个人方案 |
| schema | 局部更新的 JSON Schema 和默认值 |
| status | 当前帧状态、序号和时间 |
| frame | 最新确认帧，在线时带有 Base64 编码的 RGB24 数据 |
| layout | 灯位数组，包括 id、zone、usage、x_mm 和 y_mm |

### 可调参数

| 新增设置 | 可用值 |
| --- | --- |
| `mouse_shape`、`mouse_side` | 形状为 `linear` 或 `spot`，起亮侧为 `right` 或 `left` |
| `mouse_buttons`、`mouse_strip` | 按键为 `both`、`left` 或 `right`，鼠标联动灯带为布尔值 |
| `mouse_speed`、`mouse_range` | 速度 50–200，范围 20–180，100 为基准 |
| `mouse_color_mode`、`mouse_core`、`mouse_edge` | `follow` 跟随指尖配色；`custom` 使用两个 `#RRGGBB` 色值 |
| `mouse_brightness`、`touch_brightness`、`music_brightness` | 各层独立亮度 0–100 |

PowerShell 示例

~~~powershell
.\made90ctl.exe get
'{"mouse_clicks":true,"mouse_shape":"linear","mouse_side":"right","mouse_range":45,"mouse_speed":80,"mouse_strip":true}' | .\made90ctl.exe set -
'{"music_sensitivity":72,"touch_range":110}' | .\made90ctl.exe set -
'{"gradient_stops":[[0,"#EAF6FF"],[38,"#6EAEFF"],[100,"#1C59D4"]]}' | .\made90ctl.exe set -
.\made90ctl.exe status
~~~

例如告诉本机 AI：「用 made90ctl 先读取我的灯效，把顶部灯带亮度调到 30%，音乐换成三频分区，保留其他设置。」AI 可以运行

~~~powershell
'{"ambient_brightness":30,"music_mode":"spectrum"}' | .\made90ctl.exe set -
.\made90ctl.exe profile save "我的音乐方案"
~~~

**配置语义**　brightness 是整体亮度百分比，ambient_brightness 是灯带相对于整体的亮度，music_mode 可选 radial 或 spectrum。touch_speed 和 music_speed 以 100 表示一倍速。touch_range 是相对默认按键范围的百分比，music_range 是从键区中心到边缘的范围百分比，0 可关闭音乐层。music_sensitivity 控制音乐响应。warm_touch 仅覆盖指尖配色。gradient_stops 按中心到外缘的位置严格升序排列，位置为 0–100 的整数；首尾色标外侧保持最近色。兼容字段 core 和 edge 对应首、尾色标，同一个请求同时提供两种格式时以 gradient_stops 为准。Windows 同一登录会话中的面板和 CLI 使用互斥锁合并局部改动。配置保存在当前用户的本地应用数据目录。

**实时帧**　接收器成功应答后才发布画面。state 取 live、hive、disconnected 或 offline。只有 live 附带 rgb，解码后恰好 894 字节，灯位 id 对应字节偏移 3 × id。seq 为字符串，timestamp_ms 为 Unix 毫秒。面板以最新帧为准，来不及显示的中间帧会跳过。它呈现控制器已确认的 RGB 数值，实体灯珠的亮度和屏幕观感会有差异。灯控退出或帧超时后可看到 offline。

**高频读取**　在同一 Windows 会话中从 backend/made90_ipc.py 导入 FrameBus。复用一个实例调用 read(after)，after 使用上一帧的 seq，相同帧将省略 rgb。退出时调用 close()。这是面板使用的同一个接口。嵌入式调用不需要反复启动 CLI 进程。

**给 AI 的接入方式**　使用参数数组启动 made90ctl.exe，先调用 schema 和 get，再将局部 JSON 通过标准输入交给 set -。检查进程退出码及 ok 字段可以区分成功和错误。参考 examples/client.py。

### 已安装版本的 CLI 路径

通过开始菜单安装后，脚本可读取 installed.json 定位当前版本，补丁升级后无需写死版本目录。

~~~powershell
$install = Get-Content "$env:LOCALAPPDATA/Programs/MADE90 Lighting Studio/installed.json" -Raw | ConvertFrom-Json
& (Join-Path $install.path 'made90ctl.exe') status
~~~

## 发布下一版补丁

更新 VERSION 和 CHANGELOG.md，运行 build.cmd，在真实 MADE90 上确认实时帧和键位。将源码推送到对应版本标签，再在 GitHub Release 上传 dist 中同版本的 Windows-x64.zip 和 .sha256。发布为正式 Release 后，已安装用户可从开始菜单检查更新。每个版本号对应一份不可变的安装内容。

## 代码结构

backend/made90_live.py 合成灯效并写入设备；made90_inputs.py 读取 MADE90 的按键；made90_audio.py 分析播放设备回环；made90_wireless.py 提交灯光帧并等待确认；made90_ipc.py 提供会话内帧交换。made90_settings.py 统一校验与存储，made90ctl.py 实现 JSON 命令行接口。made90_panel.py 及 panel/ 是 Windows 面板与映射资源。

## 来源与许可

基于 Bobboom0921/MelGeek-Reactive-RGB 的 HID 灯控实现（提交 969211e），项目沿用 GNU GPL v3，详见 LICENSE。源码包含使用的上游模块和第三方声明。键位图仅含灯位索引、USB usage 和物理坐标。发布包不需要包含用户配置、Hive 芯片标识或任何音频样本。
