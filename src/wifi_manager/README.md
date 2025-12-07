# ROS WiFi Manager

**[English]**
A ROS Noetic package for managing WiFi connections (Scanning, Connecting, Hotspot) using NetworkManager via D-Bus and ActionLib.

**[中文]**
基于 ROS Noetic 的 WiFi 管理功能包。通过 D-Bus 调用 NetworkManager 实现 WiFi 扫描、连接和热点管理。使用 ActionLib 提供异步接口。

---

## Features / 功能

1.  **WiFi Scanning / WiFi 扫描**
    -   Configurable timeout.
    -   Filters duplicates.
    -   Returns list of available networks (SSID, BSSID, Signal, Security).
    -   **[中文]** 支持可配置超时的 WiFi 扫描，去重并返回热点列表（包含 SSID, 信号强度，加密方式）。

2.  **Connect to WiFi / 连接 WiFi**
    -   Supports WPA/WPA2 PSK and Open networks.
    -   Robust state monitoring (waiting for IP config).
    -   **[中文]** 支持连接 WPA/WPA2 或开放网络。包含连接状态监控（等待 IP 获取）。

3.  **Hotspot Management / 热点管理**
    -   Create/Start WiFi Hotspot (AP Mode).
    -   Input validation (SSID not empty, Password >= 8 chars).
    -   Disables `autoconnect` to prevent unwanted persistence.
    -   **[中文]** 创建/启动 WiFi 热点（AP 模式）。支持参数校验（密码长度检查）并默认禁用自动重连。

4.  **WiFi Power Control / WiFi 开关**
    -   Enable/Disable WiFi radio.
    -   **[中文]** 开启或关闭 WiFi 射频。

---

## Installation / 安装

### Dependencies / 依赖
- ROS Noetic
- Python 3
- NetworkManager (`apt install network-manager`)
- `dbus-python`

### Build / 编译
```bash
cd ~/ros_ws
catkin_make
source devel/setup.bash
```

### Install / 安装 (Release)
```bash
catkin_make install
source install/setup.bash
```

---

## Usage / 使用方法

### Run Node / 启动节点
```bash
rosrun wifi_manager wifi_node.py
```

### Actions API Interface / Action 接口说明

#### 1. ScanWifi.action (WiFi 扫描)
Scans for available networks.
扫描当前环境下的 WiFi 热点。

*   **Goal**:
    *   `bool start`: Set true to start scan. (是否开始)
*   **Result**:
    *   `WifiNetwork[] networks`: List of found networks. (扫描到的热点列表)
*   **Feedback**:
    *   `WifiNetwork found_network`: Updates as networks are found. (实时发现的热点)

#### 2. ConnectWifi.action (WiFi 连接)
Connects to a specified network.
连接到指定的 WiFi 网络。

*   **Goal**:
    *   `string ssid`: Target SSID. (目标 WiFi 名称)
    *   `string password`: Password (empty for open networks). (密码，开放网络留空)
*   **Result**:
    *   `bool success`: True if connected. (是否成功)
    *   `string message`: Status message. (状态信息)
*   **Feedback**:
    *   `string status`: Current connection step (e.g., "Initiating..."). (当前状态)

#### 3. SetHotspotState.action (热点开关)
Starts or Stops a WiFi Hotspot.
开启或关闭 WiFi 热点。

*   **Goal**:
    *   `bool enable`: True to start, False to stop. (开启/关闭)
    *   `string ssid`: Hotspot name (required for start). (热点名称)
    *   `string password`: Password (min 8 chars for start, empty for open). (密码，最少8位)
*   **Result**:
    *   `bool success`: Operation result. (操作结果)
    *   `string message`: Error or success message. (信息)
*   **Feedback**: None

#### 4. SetWifiState.action (WiFi 开关)
Enables or Disables WiFi Power.
开启或关闭 WiFi 硬件开关。

*   **Goal**:
    *   `bool enable`: True to enable, False to disable. (开启/关闭)
*   **Result**:
    *   `bool success`: Operation result. (结果)
    *   `string message`: Message. (信息)

---

## Python API (Action Client Example)

```python
import rospy
import actionlib
from wifi_manager.msg import ScanWifiAction, ScanWifiGoal

def scan():
    client = actionlib.SimpleActionClient('wifi_scan', ScanWifiAction)
    client.wait_for_server()
    client.send_goal(ScanWifiGoal(start=True))
    client.wait_for_result()
    return client.get_result().networks
```
