# 创作生产线 v2（资产库 / 分镜 / 局部重拍 / 预审）

> 本轮目标：把项目从「能跑的画布渲染器」升级为「有生产线的短剧工厂」。
> 对标对象：即梦短剧工作室（剧本 → 资产 → 分镜 → 生成 → 后期），以及可灵/清绘的镜头级重拍。
> 结论先说：**这条线补的是产品结构，不是模型能力**；模型能力走 Provider 外采，不硬碰。

---

## 一、为什么是这一层

上一轮评估的结论是"工程 4.5、内容 2.0"。内容差距里，真正掉队的不是"模型不好"，而是四件产品级的事：

| 头部厂商都有 | 我们之前 | 本轮 |
|---|---|---|
| 角色/场景资产库，分镜按 id 引用 | 只有原始文件素材表 `asset` | ✅ `prod_asset`（5 类资产，可绑定参考图/音色） |
| 镜头（shot）是一等公民 | 整剧一条 `flow_graph`，改一处全剧重跑 | ✅ `prod_shot`（镜头级状态机 + version） |
| 样片 → 成片两档 | 一次到位，试错成本高 | ✅ draft/final 两档 + 两套计价 |
| 局部重拍 | 无 | ✅ `POST /shots/{id}/rerender` 只重跑这一条 |
| 发布预审 | 只有合规字段 | ✅ 规则化预审 + 问题清单 + 评分 |
| 模型可替换 | 写死 MuseTalk | ✅ Provider 抽象（mock/local/api，auto 解析） |

即梦 2026-10-26 上线的短剧工作室，正是把"剧本—资产—分镜—生成—后期"塞进一个工作台；我们不需要复刻它的模型（Seedance 2.5 的 30 秒 4K 直出是自研底座），但**工作流这一层是可以对齐的**，而且对齐之后，接任何一家 API 都能立刻变成"我们的产品"。

---

## 二、数据模型（3 张表）

### `prod_asset` — 资产库

| 字段 | 说明 |
|---|---|
| `kind` | character / scene / prop / costume / voice |
| `name` / `description` | 描述会被拼进生成提示词（不是给人看的备注） |
| `ref_images` | JSON 数组，正面/侧面/表情，用于角色一致性 |
| `voice_id` | 音色 id（edge-tts / 火山 / 自训练） |
| `meta` | 性别、服装、seed 等自由字段，按 key 拼进 prompt |
| `status` | draft / ready / archived（删除是软删，分镜还引用着） |

关键取舍：**分镜引用 asset id，不引用文件 URL**。一旦引用 URL，换一张参考图就要改几十个镜头，跨集一致性也就无从谈起。

### `prod_shot` — 分镜

| 字段 | 说明 |
|---|---|
| `drama_id` / `episode` / `seq` | 集 + 镜号，`seq` 留空自动取 max+1 |
| `prompt` | 只写"主体+动作+运镜+光线"；角色描述由资产拼接 |
| `duration_sec` / `aspect` | 时长上限 `SHOT_MAX_DURATION_SEC=30`（对齐行业 30 秒直出） |
| `character_ids` / `scene_id` | 绑定的资产 |
| `provider` / `quality` | auto/mock/local/api；draft/final |
| `status` | draft → queued → generating → ready → approved / failed |
| `version` | 每产出一版 +1，重拍后可对比历史 |
| `task_id` | 与计费/SSE/回收共用同一个任务号 |

### `prod_review` — 发布预审

规则输出：`[{level: major|warn, code, message, shot_id}]`，`score = 100 - major*20 - warn*5`。

当前规则（都可扩展）：
- `no_shot`：整剧没有分镜 → major
- `shot_not_ready`：镜头没有可用画面 → major
- `no_ai_label`：AI 生成内容缺显式标识 → major（《人工智能生成合成内容标识办法》2025-09-01 起）
- `no_filing_no`：缺备案号 → warn
- `duration_over` / `empty_prompt` → warn

---

## 三、接口清单（`/api/v1/production`）

| 方法 | 路径 | 作用 |
|---|---|---|
| GET/POST | `/assets` | 资产列表 / 新建 |
| GET/PATCH/DELETE | `/assets/{id}` | 详情 / 编辑 / 归档（软删） |
| GET/POST | `/shots` | 分镜列表（带 summary）/ 新建 |
| GET/PATCH/DELETE | `/shots/{id}` | 详情 / 编辑（生成中 409）/ 删除 |
| POST | `/shots/{id}/render` | 出片（draft 样片 / final 成片） |
| POST | `/shots/{id}/rerender` | 局部重拍（只重跑这一条） |
| POST | `/dramas/{id}/submit-review` | 发布预审 |
| GET | `/dramas/{id}/reviews` | 预审历史 |
| GET | `/providers` | 谁能出片、为什么不能、成本口径 |

OpenAPI 路径数 144 → **153**。

---

## 四、生成层 Provider 抽象

`src/core/video_provider.py`：

```
auto → api（配了 VIDEO_API_BASE/KEY）
     → local（VIDEO_LOCAL_ENABLED=true 且 MuseTalk 权重存在）
     → mock（仅非生产环境，ffmpeg 合成，用于把整条线跑通）
```

- **mock**：`ffmpeg testsrc2` 合成，零成本、秒级。生产环境显式禁用（`ENV=prod` 直接不可用）。
- **local**：现有 MuseTalk 链路默认关闭——它重（GPU、分钟级），且新链路按镜头跑，整剧节点流程还在 `drama_render_task`。
- **api**：POST `/videos` 拿回视频地址再下载落盘，模型名走 `VIDEO_API_MODEL`（默认 `seedance-2.5`）。**没 key 就明确报不可用**，不假装成功。

上层（分镜、计费、SSE、预审、前端）完全不知道用的是哪家模型——这是本轮最重要的一条架构收益。

---

## 五、计费口径

按镜头时长折算分钟额度，写进 `billing_record`，复用两段式（预扣 → 结算 / 退还）：

| 档位 | 单价（分钟额度 / 镜头分钟） | 5 秒镜头 |
|---|---|---|
| draft 样片 | 0.5 | 0.05 分钟（下限） |
| final 成片 | 2.0 | 0.17 分钟 |

- 提交时 `reserve`，成功后 `settle`（补差额），失败 `release`（全额退）。
- 生成中重复提交返回 **409**，不会出现"点了两次扣两次"。
- 预扣失败把镜头标 `failed` 并返回 400，不留悬空 `queued`。

---

## 六、验收结果（本机实跑）

| 项 | 结果 |
|---|---|
| `scripts/test_production_v2.py` | **32 / 32 通过** |
| 既有 `scripts/test_remaining_modules.py` | **34 / 34 通过**（无回归） |
| 前端 `npm run build` | 通过，`Production-*.js` 14.96 kB（21s） |
| 产物可用性 | MinIO 对象 877 KB / `ffprobe` duration=4.0s |
| 额度账 | 20.00 → 19.77（3 次样片+1 次成片）→ 已恢复 20.00 |
| 表结构 | `prod_asset` / `prod_shot` / `prod_review` 已建（`python -m src.bootstrap`） |
| 服务 | `drama-api` / `drama-api-8101` / `drama-celery` 均 online |

测试覆盖：provider 健康、资产 CRUD 与非法 kind、镜头自动 seq、超时长拒绝、draft 出片+轮询+落库、并发 409、局部重拍 version 递增、预审驳回→补齐→通过、预审历史、列表 summary、数据自清理。

---

## 七、前端

新页面 `frontend/src/views/Production.vue`（菜单「🧬 创作生产线」，路由 `/production`）：

- 顶部：剧目切换 + provider 可用性标签 + 成本口径 + 发布预审
- 资产库 tab：类型筛选、新建/编辑（参考图按行填 URL）、归档
- 分镜 tab：镜头表（状态/版本）、出样片/出成片/重拍/看片/删除、2.5 秒轮询生成中任务
- 预审结果弹窗：评分 + 问题清单（major/warn 分色）

---

## 八、遗留（明确没做的，不假装做了）

1. **api provider 未接真实 key**：需要 `VIDEO_API_BASE/VIDEO_API_KEY` 才能出片；目前只验证了不可用时的明确报错。接哪家（火山 Seedance / 可灵 / 万相）需拍板。
2. **local provider 未接 MuseTalk**：新链路只声明可用性，实际出片仍走 `drama_render_task`；要接需把节点渲染抽成单镜头函数。
3. **分镜无时间轴**：目前是列表 + 集/镜号，缺即梦那种多轨时间轴（分割/转场/字幕在站内完成）。
4. **预审是规则不是模型**：没有画面级内容审核（涉黄/涉政/暴恐），生产环境仍需接火山内容审核。
5. **权限**：任何登录用户都能操作本租户资产；缺"编辑/审核"角色分离。
6. **资产引用计数**：归档不校验是否仍被分镜引用（软删规避了坏链，但没有提示）。

---

## 九、复跑

```powershell
cd E:\Project\ai_drama_saas\backend
& E:\Project\ai_drama_saas\.venv\Scripts\python.exe -m src.bootstrap         # 幂等建表
& E:\Project\ai_drama_saas\.venv\Scripts\python.exe scripts\test_production_v2.py
& E:\Project\ai_drama_saas\.venv\Scripts\python.exe scripts\test_remaining_modules.py
```

改代码后重启：`pm2 restart drama-api drama-api-8101 drama-celery --update-env`（Celery 已在 `celery_app.include` 注册 `src.tasks.prod_shot_task`）。
