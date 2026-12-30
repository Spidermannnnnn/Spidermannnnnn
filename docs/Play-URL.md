# 播放地址签发：让视频不再经过应用

> 一句话：应用只签发地址，字节流走 CDN 或对象存储直链。这是把「1 亿 DAU」从不可能变成可能的第一步，也是收益最大的一步。

---

## 1. 为什么必须做

之前前端直接拿 `/storage/<bucket>/<key>` 去播。这个请求会打到 FastAPI 反代，然后应用把字节流转发给客户端。

一个用户看 10 分钟视频，播放器会产生几十上百个 **Range 请求**（拖动进度条还会更多）。按 1 亿 DAU、峰值 5 万人同时在线算，就是每秒数万到数十万个连接打在应用上——而应用在这些请求里**一条业务逻辑都没执行**。

结论：视频播放的分片请求必须由 CDN/对象存储承接，应用只负责「这个人能不能看」和「给他一个短期有效的地址」。

## 2. 三种形态（按配置自动选）

| 形态 | 触发条件 | 返回 | 适用场景 |
|---|---|---|---|
| `cdn` | `CDN_ENABLED=true` + `CDN_BASE_URL` | `https://cdn.xxx/<bucket>/<key>?auth_key=...` | **生产**。CDN 回源到对象存储，带宽成本和稳定性都最优 |
| `presigned` | 未配 CDN，MinIO 可达 | MinIO 预签名直链，有效期 `PLAY_URL_EXPIRE` | 本地开发、内网、客户端与对象存储网络可达 |
| `external` | 成片是三方 URL | 原样返回 | 剧目直接用外部视频 |
| `local` | `/uploads/...` | 原样返回 | 本地兜底存储 |
| `fallback` | 对象存储不可达 | 返回库里原地址 | 避免接口 500，前端还能通过 `/storage` 看到 |
| `none` | 剧目没配视频 | `url=null` | 前端提示「暂无视频源」 |

**CDN 鉴权用的是阿里云 A 型 URL 鉴权**：`auth_key=<过期时间戳>-<随机串>-0-<md5(path-ts-rand-0-私钥)>`。
不配 `CDN_AUTH_KEY` 就返回不带签名的裸 URL，靠 CDN 侧的 referer/UA/IP 防盗链。

⚠️ 预签名 URL 的 host 是 `MINIO_ENDPOINT`。如果对象存储只在 VPC 内可达、对外是 CDN 域名，**必须用 `cdn` 形态**，否则客户端拿到的是内网地址。

## 3. 接口契约

```
GET /api/v1/drama/{drama_id}/play-url
Authorization: Bearer <token>
```

```json
{
  "drama_id": 2,
  "title": "总裁的替身新娘",
  "owned": true,
  "free_preview_sec": 90,
  "mode": "presigned",
  "url": "http://127.0.0.1:9005/drama-assets/xxx.mp4?X-Amz-Algorithm=...&X-Amz-Expires=14400&X-Amz-Signature=...",
  "expires_in": 14400
}
```

- 404：剧目不存在
- 403：`PLAY_URL_REQUIRE_OWNED=true` 且未解锁（**生产建议开启**）
- 响应带 `ETag` + `Cache-Control: private, max-age=60`，条件请求返回 304

**为什么不把 signed url 直接塞进剧目详情？** 详情是全站共享的缓存内容，播放地址是短时效凭证，混在一起会导致「缓存里的地址已经过期」这类问题，也不利于给详情做长缓存。

## 4. 配置

```dotenv
# 开发/内网：什么都不用配，默认走 MinIO 预签名
CDN_ENABLED=false
PLAY_URL_EXPIRE=14400          # 4 小时

# 生产
CDN_ENABLED=true
CDN_BASE_URL=https://cdn.your-domain.com
CDN_AUTH_KEY=<阿里云 CDN 控制台的鉴权私钥>
PLAY_URL_REQUIRE_OWNED=true
```

改完重启服务生效（配置在启动时读取）。

## 5. 部署 CDN 的步骤（阿里云为例）

1. 加速域名 `cdn.your-domain.com` 绑定到你的 CDN 域名。
2. 源站类型选 **对象存储 / 自有源**，回源到 `MINIO_ENDPOINT`（建议用内网地址，减少公网暴露）。
3. 开启 **URL 鉴权 A 型**，主鉴权密钥填 `CDN_AUTH_KEY`，鉴权参数名保持 `auth_key`。
4. 缓存规则：`mp4` / `m4s` 等视频后缀缓存 **7 天起**，`Range` 回源要放行（默认支持）。
5. 对象存储桶不要给匿名公开读——**只让 CDN 回源**。之前为了本地调试开的匿名读策略在生产应关闭。
6. 校验：用带 `auth_key` 的地址能 200/206，把 `auth_key` 改一个字符应返回 403。

## 6. 前端接入（uniapp 观众端已改）

`pages/player/player.vue`：

1. `loadDrama` 里先 `api.contentApi.dramaPlayUrl(id)` 拿地址，失败则回退详情里的 `final_video_url`，保证老后端/临时故障不黑屏。
2. 试看截断仍用 media fragment（`#t=0,<秒>`），fragment 不参与签名，对预签名/CND 地址都成立。
3. 解锁成功后**重新签发一次**（未解锁时拿到的可能是受限地址）。

## 7. 实测（2026-11-24）

```
[PASS] CDN 模式 mode=cdn            https://cdn.example.com/drama-assets/watermark/test.mp4?auth_key=...
[PASS] CDN auth_key 签名可复算       39f2ec7ec69f == 39f2ec7ec69f
[PASS] 外链 mode=external
[PASS] mode 为 cdn/presigned        mode=presigned
[PASS] 返回签名有效期               expires_in=14400
[PASS] 签发地址能拉到字节流          status=206 bytes=1024 type=video/mp4
[PASS] 播放地址带 ETag / 条件请求 304
[PASS] 不存在的剧目返回 404
```

复跑：

```powershell
# CWD=backend，服务已在跑
& ..\.venv\Scripts\python.exe scripts\test_play_url.py --base http://127.0.0.1:8100
```

## 8. 已知边界

| 项 | 说明 |
|---|---|
| 试看限制 | `#t=0,N` 是**客户端**截断，抓包拿到完整地址仍可看完。真正防白嫖要靠「未解锁只签发试看片段的资源」或分片加密（DRM/HLS AES-128），当前未做 |
| `PLAY_URL_REQUIRE_OWNED` | 默认 false 以兼容现有前端流程；生产必须开 |
| 匿名读策略 | 本地桶开了匿名读便于调试，生产应关闭并只允许 CDN 回源 |
| 防盗链 | 未配 `CDN_AUTH_KEY` 时地址无签名，任何人拿到即可播放，仅适合内网 |
| 多清晰度 | 目前只有一条成片地址，没做多码率/HLS 自适应，1 亿 DAU 场景需要转码出多档并做 HLS 切片 |
