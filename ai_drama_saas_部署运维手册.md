# 短剧工场（ai_drama_saas）Windows 生产部署与运维手册

> 适用：单机 Windows + nssm 服务 + pm2 托管的业务进程
> 目标：重启/登录后全栈自愈，无需人工干预
> 本文档所有路径、任务名、端口均为实测值，换机器时按「环境差异表」替换即可

---

## 一、架构分工（先搞懂谁管谁）

| 层 | 托管方式 | 进程 | 会话 | 说明 |
|---|---|---|---|---|
| 基础设施 | nssm 服务 | PostgreSQL、Memurai(Redis)、MinIO、MediaMTX、WebProxy(nginx) | session=0 | 不登录也活着，开机自启 |
| 业务进程 | pm2 | drama-api(8100)、drama-celery | 用户会话 | 绑当前用户，登录后拉起 |
| 兜底/自检 | 计划任务 | start_all、boot_check | — | 校验端口+探活，不重复拉起 |

**核心原则**：nssm 管基础设施（session=0，稳定），pm2 管业务代码（迭代快，热重载方便）。两者不要交叉托管。

---

## 二、环境差异表（换机器只改这些）

| 项 | 本机会值 | 说明 |
|---|---|---|
| 项目根 | `E:\Project\ai_drama_saas` | 换盘符/目录全局替换 |
| Python 环境 | `.venv\Scripts\python.exe` | 虚拟环境，勿用系统 Python |
| Node 目录 | `D:\Dowload\Node\node-v22.19.0-win-x64` | **必须显式钉死，见第五节** |
| npm 全局根 | `<Node目录>\node_modules` | pm2 装在这里 |
| pm2.cmd | `C:\Users\<用户>\AppData\Roaming\npm\pm2.cmd` | npm 全局 bin |
| PM2_HOME | `C:\Users\<用户>\.pm2` | dump 存放处 |
| Windows 用户 | `HP` | 脚本里写死的用户名需替换 |

---

## 三、脚本清单（scripts/ 目录）

只保留这四个，其余 `.bak*` 全是历史包袱，删掉。

| 文件 | 作用 | 谁调用 |
|---|---|---|
| `start_all_services.ps1` | 主逻辑：验 nssm 服务 + 9 端口 + HTTP 探活；pm2 已在跑则 `skip resurrect` | 被 .cmd 包 |
| `start_all_services.cmd` | 包装器，供计划任务/双击调用 | 计划任务 AIDrama-BootCheck 复用 |
| `pm2_resurrect_now.cmd` | **不 sleep**，钉死 PATH 后 resurrect | 计划任务 AIDramaPM2 |
| `restart_all_services.ps1` | 全栈重启（停→起） | 手动 |

### pm2_resurrect_now.cmd 模板（关键，逐字照抄）

```bat
@echo off
set PM2_HOME=C:\Users\<用户>\.pm2
set NODE_DIR=D:\Dowload\Node\node-v22.19.0-win-x64
set PATH=%NODE_DIR%;%APPDATA%\npm;%SystemRoot%\System32;%SystemRoot%
set PM2=%APPDATA%\npm\pm2.cmd
echo [%DATE% %TIME%] resurrect start user=%USERNAME% >> "E:\Project\ai_drama_saas\logs\pm2_boot.log"
where node >> "E:\Project\ai_drama_saas\logs\pm2_boot.log" 2>&1
if not exist "%PM2%" goto :fallback
"%PM2%" resurrect >> "E:\Project\ai_drama_saas\logs\pm2_boot.log" 2>&1
goto :done
:fallback
call pm2 resurrect >> "E:\Project\ai_drama_saas\logs\pm2_boot.log" 2>&1
:done
echo [%DATE% %TIME%] done exit=%ERRORLEVEL% >> "E:\Project\ai_drama_saas\logs\pm2_boot.log"
```

`where node` 那行会落进日志 —— 开机跑完一看就知道 PATH 对不对，排障极好用。

---

## 四、计划任务配置

| 任务名 | 触发 | Action | 状态 | 说明 |
|---|---|---|---|---|
| **AIDramaPM2** | 登录 + 延迟 30s | `pm2_resurrect_now.cmd` | Ready ✅ | 拉业务进程，主力 |
| AIDrama-BootCheck | 开机 + 延迟 60s | `boot_check.ps1` | Ready | 自检落日志，不改状态 |
| AIDrama-Stack | 开机 | `stack_supervisor.ps1 -MinioOnly` | **Disabled 🚫** | 老黑框路，别启用 |
| AIDrama_ElevRunner | — | `_elev_run.ps1` | Ready | 提权辅助 |

### 重建 AIDramaPM2（换机器时）

```powershell
$act = New-ScheduledTaskAction -Execute "E:\Project\ai_drama_saas\scripts\pm2_resurrect_now.cmd"
$trg = New-ScheduledTaskTrigger -AtLogOn
$trg.Delay = "PT30S"
$s = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 5) `
       -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 1) `
       -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "AIDramaPM2" -Action $act -Trigger $trg -Settings $s `
       -Principal (New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -RunLevel Highest) -Force
```

`RestartCount 2` = 就算被中断也会自己再跑两次。

---

## 五、四条血泪军规（重中之重）

### 军规 1：.cmd 里绝不 sleep
`timeout /t` / `Start-Sleep` 在无交互桌面的会话（开机未登录 / SYSTEM）里会被终止，抛 `0xC000013A`，脚本直接断在睡眠那行，后面的命令根本不执行。
**等待一律交给任务计划器的 `Delay`（`PT30S`），脚本里一秒都不许睡。**

### 军规 2：node 路径必须显式钉死
SYSTEM 账户 / 无登录会话的 PATH 里没有 D 盘的 node，会报 `'node' 不是内部或外部命令`。脚本开头 `set NODE_DIR=...` + `set PATH=%NODE_DIR%;...` 写死，别信系统 PATH。
**还要剔除 MSYS 的 node**：本机 `D:\Dowload\MSYS\ucrt64\bin\node` 是另一套，混进 PATH 会让 npm 全局包串味。

### 军规 3：pm2 改完立刻 save，并留备份
```powershell
pm2 save --force
Copy-Item "$env:USERPROFILE\.pm2\dump.pm2" "$env:USERPROFILE\.pm2\dump.pm2.good_$(Get-Date -Format yyyyMMdd)" -Force
```
dump 被写坏（比如 SYSTEM 用空 daemon 覆盖）时，拷回来即可。健康的 dump 约 28KB，几百字节就是空的。

### 军规 4：判活只看端口 + healthz，别信 pm2 的内存数字
Windows 下 pm2 只记 node shim 的账，`memory 0b/128kb`、`↺` 计数都不代表故障。**唯一判据**：`8100 有监听` + `/healthz 返回 ok`。

---

## 六、部署步骤（新机器从零）

1. **装基础设施**：PostgreSQL / Memurai / MinIO / MediaMTX / nginx，各自注册为 nssm 服务，确认 session=0
2. **装 Node + pm2**：`npm i -g pm2`，记下 node 目录和 `npm root -g`
3. **建虚拟环境**：`python -m venv .venv`，装依赖
4. **配 pm2 进程**：写 `ecosystem.config.js` 或手动 `pm2 start`，`pm2 save --force`
5. **放脚本**：第三节四个文件，按「环境差异表」替换路径
6. **注册计划任务**：AIDramaPM2（登录触发）+ BootCheck（开机自检）；**AIDrama-Stack 保持禁用**
7. **验 resurrect 演练**：`pm2 delete all` → `Start-ScheduledTask AIDramaPM2` → 看 healthz
8. **真重启验**：重启登录后 `pm2 list` + `healthz` + `LastTaskResult=0`

---

## 七、日常运维速查

```powershell
# 看全栈健康
cmd /c "scripts\start_all_services.cmd" 2>&1 | Select-String "PASS|FAIL|RESULT"
# 预期：RESULT: ALL GREEN + "pm2 already up - skip resurrect"

# 业务进程
pm2 list
Invoke-RestMethod "http://127.0.0.1:8100/healthz"

# 开机任务上次结果（0=成功）
(Get-ScheduledTaskInfo -TaskName "AIDramaPM2").LastTaskResult

# 开机 resurrect 日志
Get-Content "E:\Project\ai_drama_saas\logs\pm2_boot.log" | Select-Object -Last 10

# dump 被写坏时回滚
Copy-Item "$env:USERPROFILE\.pm2\dump.pm2.good_<日期>" "$env:USERPROFILE\.pm2\dump.pm2" -Force
pm2 resurrect
```

### 端口对照

| 端口 | 服务 | 端口 | 服务 |
|---|---|---|---|
| 5434 | PostgreSQL | 8888/8889 | MediaMTX |
| 6379 | Memurai(Redis) | 9997 | WebProxy 管理 |
| 9000 | MinIO | 8100 | drama-api |
| 1935 | MediaMTX RTMP | 8080 | 前端 door |

---

*文档基于 2026-12-26 排障实测整理。核心教训：服务本身没坏，坏的是脚本行结尾、dump 没 save、.cmd 里 timeout、SYSTEM 无 node PATH —— 四条都已落地修复。*
