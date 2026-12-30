# 剧目合规模块说明

> 改造时间：2026-11-24 · 依据：《微短剧发展管理办法》（2026-09-01 施行）对备案、内容标识与素材授权的要求

## 1. 数据库字段

`drama` 表新增 5 列（迁移脚本 `backend/scripts/migrate_drama_compliance.py`，幂等）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `filing_no` | VARCHAR(64) | 备案号，如「网剧审字（2026）第001号」 |
| `ai_generated` | BOOLEAN NOT NULL DEFAULT true | 是否 AI 生成内容，决定观众端是否强制打标 |
| `ai_label_text` | VARCHAR(128) | 观众端展示的标识文案，默认「本剧由AI生成」 |
| `asset_license` | VARCHAR(512) | 素材授权说明/授权书链接（人脸、配乐、字体等） |
| `compliance_note` | TEXT | 合规备注（审核意见、待补材料） |

## 2. 合规状态判定

后端 `_compliance_status()` 返回四种：

| 状态 | 含义 |
|---|---|
| `complete` | 已上架，且备案号 + 素材授权都已填 |
| `missing_filing` | 已上架但缺备案号（红色，优先处理） |
| `missing_license` | 已上架，有备案号但缺素材授权（橙色） |
| `not_published` | 草稿或已下架 |

## 3. 后端接口

- `GET /api/v1/drama-admin/list` — 每行新增 `compliance_status`、`filing_no`、`ai_generated` 等
- `POST/PUT /api/v1/drama-admin[/{id}]` — 支持上述 5 个合规字段
- `GET /api/v1/drama-admin/compliance/summary` — 合规看板：已上架总数、合规齐备数、缺备案号/缺授权/缺 AI 标识的数量与清单
- `POST /api/v1/drama-admin/{id}/status` — 上架时若开启严格模式且无备案号 → 400 拒绝
- `GET /api/v1/drama/{id}`、`GET /api/v1/drama/list` — 观众端返回 `ai_generated` / `ai_label_text` / `filing_no`

### 严格模式开关

```ini
# backend/.env
COMPLIANCE_STRICT=true   # 默认 false
```

- `false`（默认）：缺备案号仍可上架，看板只做提示，不影响历史数据
- `true`：未填备案号的剧目上架直接 400，提示文案会告诉运维去补哪个字段

建议节奏：先在后台把存量剧目补完备案号 → 再打开 `COMPLIANCE_STRICT=true`，避免一刀切拦住运营。

## 4. 前端

**Web 后台 `frontend/src/views/Drama.vue`**
- 列表新增「合规」列：绿=齐备、红=缺备案号、橙=缺授权，悬停显示处理建议
- 编辑弹窗新增「合规信息」分组：备案号、AI 生成开关、观众端标识文案、素材授权、合规备注；已上架却没备案号时，分组标题旁直接飘红提示
- 顶部「🛡️ 合规看板」按钮：四个统计卡 + 缺项清单，每行可一键跳到编辑

**观众端 `uniapp-client`（Vue2 语法）**
- `pages/player/player.vue`：播放页左上角「AI」角标 + 标识文案；顶部展示标题、简介与备案号
- `pages/drama-list/drama-list.vue`：封面左下角「AI」角标，按 `ai_generated !== false` 显示

## 5. 实测记录

| 用例 | 结果 |
|---|---|
| 后台列表 3 部剧目全部返回 `missing_filing` | ✅ |
| 合规看板计数：published=3 / complete=0 / 缺备案号=3 / 缺授权=3 | ✅ |
| 给 #1 补备案号 + 授权 → `complete` | ✅ |
| 观众端详情返回 `ai_generated=true, ai_label_text=本剧由AI生成, filing_no=网剧审字（2026）第001号` | ✅ |
| 关闭 #3 的 AI 标识 → 详情 `ai_generated=false, ai_label_text=null` | ✅ |
| 严格模式（`.env` 置 `COMPLIANCE_STRICT=true`）上架无备案号 #2 → 400 明确拒绝 | ✅ |
| 严格模式下上架有备案号 #1 → 200 | ✅ |
| `npm run build` | ✅ Drama chunk 13.36 kB |
| `docs/schema.sql` 空库回放 | ✅ 49 表 / 367 字段，种子含合规列 |

## 6. 导出成片自动叠「AI 生成」标识（已完成）

**核心模块 `backend/src/core/video_watermark.py`**

- ffmpeg `drawtext` 实现，中文字体自动挑选（`msyhbd.ttc` → `msyh.ttc` → `simhei.ttf`），`fontfile` 里盘符冒号转义为 `C\:/Windows/Fonts/...`
- 字号自适应：`max(20, int(min(w,h) * 0.030))`，720x1280 → 22px，1080x1920 → 32px
- 五个位置预设：`bottom_right` / `bottom_left` / `bottom_center` / `top_left` / `top_right`
- 文字白底黑色描边（`borderw=2`），半透明可调；编码 `libx264 -crf 20 -preset veryfast -pix_fmt yuv420p -c:a copy -movflags +faststart`（音频直接拷贝、秒开）
- `watermark_after_render()`：渲染链收尾入口，任何异常都退回未叠标成片，不让合规增强拖垮可用产物

**接口 `backend/src/routers/compliance.py`**

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/compliance/watermark/check` | ffmpeg / 字体 / 临时目录自检 |
| POST | `/api/v1/compliance/watermark` | 单部叠标，`apply=true` 回写 `final_video_url` 并记合规备注 |
| POST | `/api/v1/compliance/watermark/batch` | 批量（≤10 部），逐项成败返回 |

源视频四种来源均支持：本地绝对路径、`http(s)` 远程下载（上限 500MB）、本站 `/storage/<bucket>/<key>`（直接走 MinIO 客户端）、`/uploads/...` 本地兜底目录。成品存入 MinIO 素材桶 `drama-assets/watermark/`，对外地址 `/storage/drama-assets/watermark/<hash>.mp4`。

若源本身已是叠标产物，接口会返回 `warning`：同位置重复叠标会出现文字重影（实测结构色卡视频，`bottom_center` + 原 `bottom_right` 并排无重影，同位置则重叠）。

**渲染链尾接入**
`src/tasks/drama_render_task.py` 在 `concat_videos` 之后调用 `maybe_watermark()` → `watermark_after_render()`，由 `AI_WATERMARK_ENABLED`（默认 true）/ `AI_WATERMARK_TEXT` / `AI_WATERMARK_POSITION` / `AI_WATERMARK_FONT` 控制。

**后台入口**
`frontend/src/views/Drama.vue` 操作列「叠AI标」→ 弹窗选择文案/位置/源成片 → 结果弹窗内嵌视频预览 + 复制完整地址 + 「设为成片地址」（写回 `final_video_url` 并追加合规备注）。开发态 `vite.config.ts` 已为 `/storage` 加 MinIO 代理，弹窗里的视频可直接播放。

**CLI 批量工具 `backend/scripts/watermark_video.py`**

```powershell
# 环境自检
..\.venv\Scripts\python.exe scripts\watermark_video.py --check
# 单文件
..\.venv\Scripts\python.exe scripts\watermark_video.py --src D:\out\ep01.mp4 --frame
# 整目录（自动跳过已叠标的 *_ai 文件）
..\.venv\Scripts\python.exe scripts\watermark_video.py --dir D:\out
```

## 7. 实测记录（水印）

| 用例 | 结果 |
|---|---|
| `/watermark/check` | ✅ `ok=true`，ffmpeg 9.0.2、字体 `msyhbd.ttc`、临时目录可写 |
| 本地源叠标（720x1280 / 5.0s） | ✅ 1.5s 完成，成品 720x1280，抽帧中文清晰 |
| HTTP 远程源（w3.org trailer，854x480 / 52.2s） | ✅ 7.0s 完成，`source_type=remote` |
| MinIO 源（`/storage/drama-assets/watermark/...`）二次叠标 | ✅ `source_type=minio`，客户端直取不绕 HTTP |
| `apply=true` 回写成片地址 | ✅ 库内 `final_video_url` 更新，合规备注追加时间戳记录 |
| 批量 [有效剧目, 999] | ✅ `total=2 success=1`，不存在剧目返回「剧目不存在」 |
| 错误分支：不存在剧目 / 源不存在 / 非法位置 / 批量超 10 部 | ✅ 404 / 400 / 400 / 400，文案明确 |
| 同位置重复叠标 | ⚠️ 可执行但返回 `warning` 提示重影风险 |
| 渲染链尾 `watermark_after_render`（开关 on/off） | ✅ 开启产出 `_ai.mp4`，关闭原样返回 |
| CLI `--check` + 单文件 + 抽帧 | ✅ |
| MinIO 匿名读成品 | ✅ `200 video/mp4` |
| `npm run build` | ✅ Drama chunk 17.14 kB |

## 8. 尚未实现

- 备案号格式校验（各省编号规则不同，暂只做非空校验）
- 合规材料附件上传（当前 `asset_license` 存文本/链接，可改接 `POST /api/v1/asset/upload` 存 PDF 授权书）

