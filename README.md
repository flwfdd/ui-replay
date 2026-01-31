# Android UI Record & Replay System

一个轻量级的 Android 操作采集与回放工具集，专为 UI 自动化测试和 Agent 行为分析设计。支持高清视频录制、底层输入事件捕获以及 UI Agent 的指令级跟踪。

## ✨ 核心功能

*   **双模式录制**:
    *   **人工操作**: 录制用户的屏幕触摸、滑动、按键等操作。
    *   **Agent 跟踪**: 自动拦截并记录 UI Agent (如 AutoGLM) 发出的所有 ADB 命令。
*   **多维度数据**: 同时生成 MP4 视频、原始 `getevent` 日志和结构化 JSONL 轨迹。
*   **双模式回放**:
    *   **Event Replay**: 基于 `uiautomator2` 的像素级精确回放（适用于复现 Bug）。
    *   **ADB Replay**: 基于 ADB 命令的逻辑回放（适用于验证 Agent 决策）。
*   **无侵入**: 无需 Root，兼容模拟器和真机。

## 🚀 快速开始

### 环境要求

*   Python 3.10+
*   ADB (Android Debug Bridge)
*   [scrcpy](https://github.com/Genymobile/scrcpy) (用于视频录制)
*   [uv](https://github.com/astral-sh/uv) (推荐) 或 pip

### 安装

1.  克隆仓库并进入目录。
2.  安装依赖：
    ```bash
    uv sync
    # 或者
    pip install -r requirements.txt
    ```

### 1. 录制 (Recording)

#### 模式 A: 录制人工操作

直接运行录制脚本，在设备上进行操作，完成后按 `Ctrl+C` 结束。

```bash
uv run record.py --out my_manual_test
```

#### 模式 B: 录制 UI Agent

使用 `--command` 参数指定 Agent 的启动命令。系统会自动配置 ADB 代理，捕获 Agent 的所有操作。

```bash
uv run record.py --out my_agent_test --command "./scripts/run_autoglm.sh"
```

**参数说明**:
*   `--out <dir>`: 输出目录（默认为 `record_output`）。
*   `--serial <serial>`: 指定设备序列号（多设备时必选）。
*   `--command <cmd>`: 要运行的 Agent 命令。

### 2. 回放 (Replaying)

#### 模式 A: 事件级回放 (Event Replay)

重放底层的触摸事件，精确还原手指轨迹。

```bash
uv run replay.py my_manual_test --mode event
```

#### 模式 B: 指令级回放 (ADB Replay)

重放 Agent 发出的 ADB 命令，复现 Agent 的逻辑流程。

```bash
uv run replay.py my_agent_test --mode adb
```

**参数说明**:
*   `--mode <event|adb>`: 回放模式（默认为 `event`）。
*   `--serial <serial>`: 指定回放目标设备（支持与录制设备不同）。

## 📂 输出产物说明

录制完成后，输出目录将包含以下文件：

| 文件名 | 说明 |
|---|---|
| `raw_video.mp4` | 屏幕录像文件 |
| `raw_events.txt` | 原始 Linux Input 事件日志 (`getevent` 输出) |
| `trace.jsonl` | 清洗后的标准化触摸事件流 (用于 Event Replay) |
| `adb_trace.jsonl` | 拦截到的 ADB 命令日志 (仅 Agent 模式生成) |
| `device_info.json` | 设备屏幕分辨率及输入设备参数 |

## 🛠️ 项目架构

```
/
├── record.py           # [入口] 录制控制器
├── replay.py           # [入口] 回放控制器
├── utils/
│   ├── adb_monitor.py  # 负责 getevent 日志流的实时捕获
│   ├── adb_proxy.py    # 负责拦截和转发 ADB 命令的代理脚本
│   └── normalizer.py   # 负责日志清洗、坐标映射和格式转换
└── requirements.txt    # 项目依赖
```

### 原理解析

1.  **输入采集**: 使用后台线程执行 `adb shell getevent -l -t`，通过 Socket 流式读取并保存原始数据。
2.  **ADB 代理**: 利用 `PATH` 环境变量优先级机制，将自定义的 `adb` 脚本置于系统路径之前。Agent 调用 `adb` 时实际上调用的是代理脚本，代理记录参数后再调用真实 ADB。
3.  **坐标标准化**: 录制前自动采集 `getevent -p` 获取硬件坐标范围（min/max），结合 `wm size` 屏幕分辨率，将原始硬件坐标映射为统一的像素坐标。

## ⚠️ 注意事项

*   **模拟器**: 请在模拟器设置中关闭 "Hardware Keyboard"，确保软键盘能正常弹出，否则部分输入事件可能无法被捕获。
*   **Scrcpy**: 请确保 `scrcpy` 已安装并配置在 PATH 中，或通过 `SCRCPY_PATH` 环境变量指定路径。
*   **多点触控**: 目前 Event Replay 主要针对单点触控进行了优化，多点触控支持处于实验阶段。
