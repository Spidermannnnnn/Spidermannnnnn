# 真机 / 局域网联调指南

手机、平板、同事电脑连同一 Wi-Fi，直接访问你电脑上的后端与 H5 调试页。
适用于：`uniapp-client`（HBuilderX 工程，Vue2 语法）、`backend`（FastAPI，端口 8000）。

---

## 1. 一条命令起后端（监听 0.0.0.0）

PowerShell 里执行：

```powershell
cd E:\Project\ai_drama_saas
pwsh -File scripts\lan-dev.ps1
```

脚本会做的事：

1. 自动识别物理网卡（跳过 WSL / Hyper-V 虚拟网卡）的局域网 IP；
2. 检查 8000 端口是否被占（占了会提示旧进程 PID）；
3. 打印手机该访问的全部地址；
4. 以 `--host 0.0.0.0 --port 8000` 启动 uvicorn。

常用参数：

```powershell
# 需要开发热重载
pwsh -File scripts\lan-dev.ps1 -Dev

# 首次使用可顺手放行防火墙（需要管理员权限的终端）
pwsh -File scripts\lan-dev.ps1 -OpenFirewall
```

当前这台机器实测识别到的 IP 是 `192.168.18.204`，所以手机应访问：

| 用途 | 地址 |
| --- | --- |
| 健康检查 | `http://192.168.18.204:8000/healthz` |
| 接口文档 | `http://192.168.18.204:8000/docs` |
| 业务前缀 | `http://192.168.18.204:8000/api/v1` |

> 注意健康检查路径是 `/healthz`，不是 `/health`（后者会 404）。

---

## 2. 放行 Windows 防火墙

手机连不上通常是 Windows 防火墙拦了入站。二选一：

**A. 脚本自动加规则（推荐）**

```powershell
# 以管理员身份打开 PowerShell 再执行
cd E:\Project\ai_drama_saas
pwsh -File scripts\lan-dev.ps1 -OpenFirewall
```

脚本会创建名为 `ai_drama_saas backend 8000` 的入站规则，只对「专用网络」生效。

**B. 手动加**

```powershell
New-NetFirewallRule -DisplayName "ai_drama_saas backend 8000" `
  -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8000 -Profile Private
```

检查是否已生效：

```powershell
Get-NetFirewallRule -DisplayName "ai_drama_saas backend*" |
  Select-Object DisplayName, Enabled, Direction, Action, Profile
```

如果当前网络在系统里被标成「公用网络」，规则不会匹配 —— 到「设置 → 网络和 Internet → 你的 Wi-Fi → 网络配置文件」切成「专用网络」。

---

## 3. 手机浏览器先验通

手机连同一个 Wi-Fi（关掉移动数据），浏览器打开：

```
http://192.168.18.204:8000/healthz
```

返回 `{"status":"ok"}` 说明网络这一层已经通了。打不开就是防火墙 / 不同网段 / IP 变了的问题，先解决这个再往下走。

---

## 4. 观众端（uniapp）怎么指到这个后端

`uniapp-client\utils\config.js` 已改成自动判定，分两种情况：

### 4.1 H5 运行时 —— 全自动，不用改代码

```js
// #ifdef H5
const host = window.location.hostname   // 手机访问 http://192.168.18.204:8080
return 'http://' + host + ':8000'        // 接口自动变 http://192.168.18.204:8000
// #endif
```

也就是说：手机用 HBuilderX 内置浏览器服务打开 `http://192.168.18.204:8080`，接口请求会自动跟着变成同一个 IP 的 8000 端口，不需要手工改任何文件。

前提是 HBuilderX 的「运行 → 运行到浏览器」允许局域网访问：

- `manifest.json` → H5 配置 → 把「端口」设成固定值（如 `8080`），别用随机端口；
- HBuilderX「设置 → 运行配置」里开启「允许局域网访问」；
- 若被拦，用 `ipconfig` 确认端口确实在监听：`Get-NetTCPConnection -LocalPort 8080 -State Listen`。

### 4.2 APP / 微信小程序真机 —— 必须手填 IP

真机里 `127.0.0.1` 指的是手机自己，所以 mapper 不能自动探测。改这一行：

```js
// uniapp-client/utils/config.js
const MANUAL_LAN_BASE_URL = 'http://192.168.18.204:8000'
```

换成你当前电脑的局域网 IP，重新打包/运行即可。

临时不想改代码也可以在运行时覆盖（比如在调试控制台执行一次）：

```js
uni.setStorageSync('API_BASE_URL', 'http://192.168.18.204:8000')
```

代码里 `resolveBaseUrl()` 会优先读这个 storage 值，清掉就回退默认：

```js
uni.removeStorageSync('API_BASE_URL')
```

### 4.3 小程序额外要求

微信小程序后台「开发 → 开发设置 → 服务器域名」只接受 **https + 备案域名**。
真机预览时在微信里打开「调试模式 / 不校验合法域名」（微信开发者工具 → 详情 → 本地设置 → 勾选「不校验合法域名、web-view、TLS 版本以及 HTTPS 证书」），才能请求 `http://192.168.x.x:8000`。

---

## 5. 跨域（CORS）已放宽到私网

后端新增 `CORS_ORIGIN_REGEX`，放行 `localhost / 127.0.0.1 / 192.168.x.x / 10.x.x.x / 172.16-31.x.x` 的任意端口：

```python
# backend/src/config.py
CORS_ORIGIN_REGEX: str = r"http://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}):\d+"
```

实测预检结果：`OPTIONS http://192.168.18.204:8000/api/v1/drama/list` + `Origin: http://192.168.18.204:5173` → `200`，`Access-Control-Allow-Origin: http://192.168.18.204:5173`。

生产环境请把这条正则清空（`CORS_ORIGIN_REGEX=`），只保留白名单域名 —— `config.py` 的启动自检在 `ENV=production` 下不允许 `*`。

---

## 6. 常见故障对照表

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| 手机打开 `/healthz` 超时 | 防火墙拦了 8000 | 见第 2 节加规则；确认网络配置文件是「专用」 |
| 手机打开直接「无法连接」 | 手机和电脑不在同一网段（一个连 Wi-Fi、一个插网线到别的网段） | 都连同一个 Wi-Fi，或用 `ping 192.168.18.204` 双向验证 |
| 昨天好好的今天不行 | DHCP 换了 IP | 重新跑 `scripts\lan-dev.ps1` 看新 IP，同步改 `MANUAL_LAN_BASE_URL` |
| 后端日志显示 `Uvicorn running on http://127.0.0.1:8000` | 起在 127.0.0.1 上了，手机连不进来 | 必须用 `--host 0.0.0.0`，直接用 `scripts\lan-dev.ps1` |
| 页面能开但接口 403/401 | 没登录或 token 过期 | 先走 `/pages/login` 登录；uniapp 的 `request.js` 会自动带 `Authorization` |
| 页面能开、接口报跨域 | Origin 不在白名单 | 确认 `CORS_ORIGIN_REGEX` 生效（需重启后端） |
| 小程序报「不在以下 request 合法域名列表中」 | 小程序域名白名单 | 开发者工具勾「不校验合法域名」，或换成备案 https 域名 |
| 前端连的是 8001 端口 | 旧配置残留 | 本项目后端只有 8000；`frontend` 用 `VITE_API_BASE_URL || /api/v1`，不要硬编码端口 |

---

## 7. 联调完成后的收尾

```powershell
# 停掉后端
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
  Where-Object { $_.CommandLine -like '*uvicorn*' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

# 删除临时的防火墙规则（不再联调时）
Remove-NetFirewallRule -DisplayName "ai_drama_saas backend 8000"
```

`MANUAL_LAN_BASE_URL` 保留当前 IP 即可，换网络时再改。
