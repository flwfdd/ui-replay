# 任务描述：构建 Android 操作采集、同步与回放系统 (MVP)

## 1. 项目目标

构建一个 Python 工具集，能够在 Android 虚拟机或真机上录制 **用户操作日志**、**屏幕视频** 以及 **UI Agent 执行指令**。系统支持两种模式的操作回放：基于底层触摸事件的高精度回放，以及基于 ADB 命令的逻辑回放。

## 2. 技术栈选型

*   **宿主机语言**: Python 3.10+
*   **ADB 通信**: `adbutils` (纯 Python ADB 客户端), `subprocess` (用于代理转发)
*   **视频录制**: `scrcpy` (系统级命令)
*   **操作回放**: 
    *   `uiautomator2` (底层事件回放)
    *   `subprocess` (ADB 命令回放)
*   **数据处理**: `re` (日志解析), `json` (数据存储)
*   **依赖管理**: `uv`

## 3. 系统架构与实现路径

### 阶段一：采集子系统 (Recorder)

**目标**：同时启动视频流、日志流，并支持代理拦截 UI Agent 的 ADB 指令。

1.  **多源采集**:
    *   **视频流**: 调用 `scrcpy --no-control --record video.mp4`。
    *   **输入事件流**: 使用 `adb shell getevent -l -t` 捕获原始输入事件。
    *   **ADB 指令流 (新增)**: 通过 `adb_proxy.py` 拦截并记录 UI Agent 发出的所有 ADB 命令（如 `input swipe`, `input tap`）。

2.  **ADB 代理机制**:
    *   在 `record_output/proxy_bin` 下创建伪造的 `adb` 可执行文件。
    *   修改子进程环境变量 `PATH`，使 Agent 优先调用代理 ADB。
    *   代理脚本记录命令参数、时间戳、工作目录后，转发给真实 ADB 执行。

3.  **输出产物**:
    *   `raw_video.mp4`: 屏幕录像
    *   `raw_events.txt`: 原始 `getevent` 日志
    *   `adb_trace.jsonl`: UI Agent 的 ADB 命令日志
    *   `device_info.json`: 设备屏幕分辨率与输入设备信息

### 阶段二：数据处理子系统 (Processor)

**目标**：清洗日志，生成标准化的 JSONL 数据。

1.  **输入事件清洗 (`raw_events.txt` -> `trace.jsonl`)**:
    *   解析 `getevent` 输出，提取时间戳、事件类型/代码/值。
    *   基于 `SYN_REPORT` 同步信号重组触摸事件（Down/Move/Up）。
    *   坐标归一化：将硬件坐标映射为屏幕像素坐标。
    *   多点触控支持：处理 `ABS_MT_TRACKING_ID`。

2.  **ADB 指令结构化 (`adb_trace.jsonl`)**:
    *   记录格式：`{"timestamp": 123.45, "argv": ["adb", "shell", "..."], "cwd": "..."}`。

### 阶段三：回放子系统 (Replayer)

**目标**：支持多种模式的操作复现。

1.  **模式一：事件级回放 (`--mode event`)**:
    *   使用 `uiautomator2` 重放 `trace.jsonl` 中的触摸事件。
    *   精确还原手指的滑动轨迹、点击位置。
    *   优化：过滤高频微小移动，防止阻塞通信通道。

2.  **模式二：指令级回放 (`--mode adb`)**:
    *   读取 `adb_trace.jsonl`，通过 `subprocess` 重新执行 ADB 命令。
    *   支持动态替换目标设备 Serial (`-s <new_serial>`)。
    *   自动跳过阻塞型命令（如 `logcat`, `getevent`）。
    *   适用于复现 Agent 的决策逻辑。

## 4. 交付文件结构

```bash
/
├── record.py           # 主录制脚本 (CLI入口)
├── replay.py           # 主回放脚本 (CLI入口)
├── utils/
│   ├── adb_monitor.py  # getevent 日志捕获
│   ├── adb_proxy.py    # ADB 命令拦截代理
│   └── normalizer.py   # 日志清洗与坐标映射
├── requirements.txt    # 依赖库
└── README.md           # 使用说明
```

## 5. Coding Agent 特别提示

*   **模拟器设置**: 提醒用户在模拟器设置中关闭 "Hardware Keyboard"，否则软键盘无法弹出。
*   **Scrcpy 路径**: 支持 `SCRCPY_PATH` 环境变量。
*   **ADB 代理**: 代理脚本必须具备可执行权限，且正确处理 stdin/stdout 流式转发。
