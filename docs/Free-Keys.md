# 免费 Key 路线（2026-11-24 核实）

项目里真正被卡的只有「视觉审核」和「剧本生成」两类模型 Key，其余（支付、CDN、备案号）不是免费能解决的。
下面按「能白嫖多久、要不要实名、怎么接进本项目」排序。

## 一、智谱 BigModel：视觉模型永久免费（首选）

| 模型 | 用途 | 价格 |
| --- | --- | --- |
| `glm-4.6v-flash` | 镜头抽帧审核（视觉理解，128K 上下文） | 输入免费、输出免费、缓存免费；2026-11-25 实测高峰期持续 `1305 访问量过大` |
| `glm-4.1v-thinking-flash` | 备用免费视觉审核（64K 上下文） | 输入免费、输出免费；2026-11-25 实测可 200 通 |
| `glm-4.7-flash` | 剧本生成 / 文本辅助（200K 上下文） | 输入免费、输出免费、缓存免费 |

- 注册即送 2000 万 tokens 体验包，免费模型本身不计费，额度耗尽也不影响 `*-Flash` 调用。
- 免费模型限流约 1 次/秒；我们的预审一次成片最多 3 条镜头、每镜头 3 帧，不会撞限流。
- 接口是 OpenAI 兼容：`POST https://open.bigmodel.cn/api/paas/v4/chat/completions`，
  图片用 `data:image/jpeg;base64,...` 放在 `image_url.url`，与方舟写法一致。
- 拿 Key：bigmodel.cn 登录（微信扫码即注册）→ 控制台 → API Keys → 新建「模型标准 API」。
  注意三种 Key（个人套餐 / 团队套餐 / 模型标准 API）互不通用，审核要用「模型标准 API」那把。
- 需要手机号；实名认证后额度更完整。这一步只能你本人做，我无法代注册。

## 二、阿里云百炼：每个模型 100 万 token，90 天

- 首次开通自动发放，**每个模型独立 100 万 token**，合计 70+ 模型、7000 万 token 量级。
- 限制：仅华北2（北京）地域、仅实时推理（不含 Batch/调优/部署）、有效期 90 天、需实名认证，用完转按量付费。
- 视觉模型 `qwen-vl` 系同属 OpenAI 兼容模式 `https://dashscope.aliyuncs.com/compatible-mode/v1`。
- 适合当「智谱额度用完/限流」时的备份通道。

## 三、火山方舟：没有长期免费额度

方舟按量计费，新用户只有短期试用；`VOLC_ARK_KEY` + 视觉接入点 ID 两个都要，接入成本比智谱高。
本项目已保留方舟通道，但**不建议为了免费去选它**。

## 四、本项目怎么接（代码已改好）

审核适配器 `src/core/volc_moderation.py` 现在是「任意 OpenAI 兼容视觉端点」，优先级：

1. `MODERATION_VISION_KEY` 有值 → 用它（`MODERATION_VISION_BASE` / `_MODEL` / `_PROVIDER` 可覆盖，默认智谱 `glm-4.6v-flash`）
2. 否则 `VOLC_ARK_KEY` 有值 → 走方舟
3. 都没有 → 预审只做黑屏/纯色技术校验，结论记 `moderation_unverified`（不会假装通过）

写入并验活一条命令：

```powershell
cd E:\Project\ai_drama_saas\backend
E:\Project\ai_drama_saas\.venv\Scripts\python.exe scripts\fill_keys.py --vision-key=<你的Key> --check
E:\Project\ai_drama_saas\.venv\Scripts\python.exe scripts\fill_keys.py --deepseek-api-key=<可留空>  # 剧本改用 GLM 时不用填
```

`--check` 会真发一次带图的请求，打印模型原话和 usage；401 说明 Key 类型不对，400/404 说明模型编码不对。

改完 `.env` 必须重启才生效：

```powershell
$env:PATH += ';D:\Dowload\Node\node-v22.19.0-win-x64'; pm2 restart drama-api drama-api-8101 drama-celery --update-env
```

验收：`GET /api/v1/production/providers` 的 `moderation` 从 `{"provider":"none","configured":false}`
变成 `{"provider":"zhipu","configured":true,"detail":"glm-4.6v-flash"}`。

### 4.1 没 Key 也能先把链路验通（2026-11-25 已跑，13/13）

Key 只能你本人注册，但「Key 到手后链路通不通」不必等 Key。有两个脚本：

- `backend\scripts\mock_vision_endpoint.py`：本地 OpenAI 兼容假端点，校验 `Authorization: Bearer`、
  `model`、`messages`、`image_url` 的 `data:image/...` 是否都在，并按 `--risk none/medium/high/deny` 返回判定。
- `backend\scripts\test_moderation_free_path.py`：起 4 个桩端点，把 `audit_frames()` 的六个分支全打一遍
  （真发 HTTP、真带 2.9MB 图转 base64）。

```powershell
cd E:\Project\ai_drama_saas\backend
E:\Project\ai_drama_saas\.venv\Scripts\python.exe scripts\test_moderation_free_path.py
```

实测结果 `RESULT: ALL GREEN pass=13 fail=0`：

| 场景 | 期望 | 实测 |
|---|---|---|
| 没配 Key | `configured()=False`，`audit_frames` 返回 `None`（上层记 unverified，不假装通过） | PASS |
| `risk=none` | `True`，无告警 | PASS |
| `risk=medium` | `False` + `moderation_review`（进人工队列） | PASS |
| `risk=high` | `False` + `moderation_blocked`（拒绝） | PASS |
| 端点 401（Key 类型不对） | `None` + `moderation_api_error` | PASS |
| 端点连不上 | `None` + `moderation_api_error` | PASS |

结论：**免费视觉审核的客户端这一侧已经是对的**，剩下的只有「把 401 变成 200」——
也就是你去 bigmodel.cn 拿一把「模型标准 API」的 Key 填进 `.env`（一条命令，带 `--check` 真验活）。

### 4.2 真实 Key 接入实测（2026-11-25）

本机已写入一把「模型标准 API」Key，并直接探测同一账号下的视觉模型：

| 模型 | 实测结果 | 结论 |
| --- | --- | --- |
| `glm-4.6v-flash` | HTTP 429，`1305 该模型当前访问量过大，请您稍后再试` | 模型编码与 Key 类型无误，但高峰期不可用 |
| `glm-4.1v-thinking-flash` | HTTP 200；真实人像帧返回审核 JSON，适配器解析为 `risk=none`，`passed=True` | 当前 `.env` 已切到这把免费备用模型 |
| `glm-4.1v-thinking-flashx` / `glm-4.6v-flashx` / `glm-4.6v` / `glm-5.3-flash*` | HTTP 429，`1113 余额不足或无可用资源包` | 付费模型，当前账号不可用 |

回归结果：

- 本地桩链路：`test_moderation_free_path.py` → `ALL GREEN pass=13 fail=0`
- 适配器解析与映射：`test_volc_moderation.py` → `21 / 21` 通过
- 真实后端适配器：`audit_frames(["uploads/avatars/linwan.png"])` → `passed=True, labels=[], issues=[]`

当前配置：

```env
MODERATION_VISION_PROVIDER=zhipu
MODERATION_VISION_BASE=https://open.bigmodel.cn/api/paas/v4
MODERATION_VISION_MODEL=glm-4.1v-thinking-flash
```

如果后续 `glm-4.6v-flash` 拥堵缓解，可把 `MODERATION_VISION_MODEL` 改回 `glm-4.6v-flash` 后重启 API/Celery。

## 五、这次没做成的事（事实）

我尝试用浏览器直接替你建 Key：打开 bigmodel.cn 的 API Keys 页 → 跳登录页 → 两次请求你接管登录（第二次你点了跳过）。
智谱注册要手机号/微信身份确认，属于只有你本人能完成的步骤，所以我停在这里，没有伪造任何 Key。
