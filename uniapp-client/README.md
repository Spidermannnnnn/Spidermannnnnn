# uniapp-client 观众端（AI短剧 App / H5 / 小程序）

面向 C 端观众：浏览短剧、播放、钱包充值、兑换码、推广分销。
后端复用 `backend`（FastAPI，默认 `http://127.0.0.1:8000`，业务前缀 `/api/v1`）。

---

## 一、目录结构

```
uniapp-client/
├── main.js               Vue2 入口
├── App.vue               应用级样式与生命周期
├── manifest.json         各端配置（H5 / 微信 / App）
├── pages.json            页面路由与下拉刷新开关
├── uni.scss              全局样式变量
├── api/index.js          接口集中定义（含「已对接 / 待后端」标记）
├── utils/config.js       BASE_URL 与超时配置（改这里换环境）
├── utils/request.js      uni.request 封装（token、401、错误提示、上传）
└── pages/
    ├── login/login.vue        登录（OAuth2 表单提交）
    ├── drama-list/…           短剧列表（分页 + 下拉刷新 + 触底加载）
    ├── player/…               播放（试看截断 + 解锁遮罩）
    ├── wallet/…               钱包（余额 + 收支明细分页 + 创建充值订单）
    ├── redeem/…               兑换码充值
    ├── cps/…                  推广分销（开通推广位、佣金统计）
    └── mine/mine.vue          我的（余额卡片 + 功能入口）
```

---

## 二、运行方式

**方式 1：HBuilderX（推荐，工程已按 HBuilderX 结构组织）**

1. HBuilderX → 文件 → 导入 → 选择 `uniapp-client` 目录
2. 修改 `utils/config.js` 里的 `BASE_URL`（见下）
3. 运行 → 运行到浏览器（H5）/ 运行到小程序模拟器

**方式 2：CLI**（工程暂未带 `package.json`，如需 CLI 需先补）

```bash
npm init -y
npm i -D @dcloudio/vite-plugin-uni @dcloudio/uni-cli-shared
```

---

## 三、接口地址配置（重要）

`utils/config.js` 现在是**自动判定 + 手动兜底**，不再是一行硬编码：

```js
// 真机（APP / 小程序）用的地址：改这一行即可，当前已填本机实测 IP
const MANUAL_LAN_BASE_URL = 'http://192.168.18.204:8000'

// 生产：打正式包时填备案域名
const PROD_BASE_URL = ''
```

优先级（`resolveBaseUrl()`）：运行时 storage 覆盖 > `PROD_BASE_URL` > H5 自动探测 > `MANUAL_LAN_BASE_URL`。

| 运行环境 | 地址来源 | 是否要改代码 |
| --- | --- | --- |
| H5（浏览器） | `window.location.hostname + :8000`，手机访问 `http://192.168.x.x:8080` 时接口自动指向同 IP 的 8000 | 不用改 |
| APP / 小程序真机 | `MANUAL_LAN_BASE_URL` | 改一行成本机 IP |
| 调试临时覆盖 | `uni.setStorageSync('API_BASE_URL', 'http://192.168.x.x:8000')` | 不改文件 |
| 生产 | `PROD_BASE_URL` | 打正式包时填 |

后端 CORS 现在通过 `CORS_ORIGIN_REGEX` 放行全部私网地址（任意端口），H5 换了端口也不用改 `.env`。
局域网联调的完整步骤见 **[docs/LAN-Debug.md](../docs/LAN-Debug.md)**，后端用 `scripts\lan-dev.ps1` 一键起在 `0.0.0.0:8000`。

---

## 四、已对接（后端确实存在，可直接用）

| 前端调用 | 后端接口 | 说明 |
|---|---|---|
| `authApi.login` | `POST /api/v1/auth/login` | `OAuth2PasswordRequestForm` 表单提交，返回 `access_token` |
| `authApi.register` | `POST /api/v1/auth/register` | JSON body `{ username, password }`；成功后直接返回 `access_token` + `user_id`，同时建钱包（余额 0）并绑定「普通用户」角色 |
| `authApi.me` | `GET /api/v1/auth/me` | 返回 id / username，用于充值下单带 user_id |
| `walletApi.detail` | `GET /api/v1/wallet` | 余额，租户与用户由 token 自动推导 |
| `walletApi.records` | `GET /api/v1/wallet_record?page=&size=` | 收支明细，分页 |
| `redeemApi.use` | `POST /api/v1/redeem/use` | body `{ code }`，返回 `add_render_minutes / add_storage_gb` |
| `rechargeApi.create` | `POST /api/v1/recharge` | body `{ tenant_id, user_id, amount, pay_method }`；返回订单字段 + `pay_params`（`provider/mock/pay_url` 或 `code_url` / `qr_code`） |
| `rechargeApi.list` | `GET /api/v1/recharge?page=&size=` | 充值订单列表，返回 `{ list, total }` |
| `rechargeApi.status` | `GET /api/v1/recharge/{order_no}/status` | 返回 `{ order_no, status, amount, pay_time }`，用于支付后轮询到账 |
| `rechargeApi.mockPay` | `POST /api/v1/recharge/mock-pay?order_no=` | 仅 `PAY_PROVIDER=mock` 且非生产可用，直接标记 success + 钱包入账 |
| `assetApi.upload` | `POST /api/v1/asset/upload` | multipart，字段名 `file` |
| `cpsApi.createPromoter` | `POST /api/v1/cps/promoter` | body `{ tenant_id, user_id, rate }`，需 `cps:create` 权限（admin 已带 `*`） |
| `cpsApi.createLink` | `POST /api/v1/cps/link` | body `{ promoter_id, target_script_id? }`，返回 `link_code` |
| `cpsApi.stat` | `GET /api/v1/cps/stat?promoter_id=` | 返回 `{ total_commission, order_count }` |
| `contentApi.dramaList` | `GET /api/v1/drama/list?status=published&page=&size=` | 返回 `{ list, total }`，字段含 `title/cover/desc/price/final_video_url/free_preview_sec` |
| `contentApi.dramaDetail` | `GET /api/v1/drama/{id}` | 额外返回 `owned`（当前用户是否已解锁） |
| `contentApi.payOwned` | `GET /api/v1/pay/owned` | 返回已解锁剧目 id 数组，如 `[1,2]` |
| `contentApi.payCreate` | `POST /api/v1/pay/create` | body `{ drama_id }`，钱包余额扣款；余额不足返回 400 + detail；重复解锁幂等返回 `already_owned` |
| `contentApi.purchases` | `GET /api/v1/pay/purchases` | 我的已购列表（含剧目标题/封面/实付/时间） |

> 注意：`/auth/login` 必须表单编码（`application/x-www-form-urlencoded`），发 JSON 会被 FastAPI 判 422。`utils/request.js` 的 `postForm` 已处理。

---

## 五、支付网关现状（mock 沙箱已跑通）

`POST /api/v1/recharge` 生成订单后会调用 `backend/src/core/payment_gateway.py` 下单，按 `PAY_PROVIDER` 返回不同 `pay_params`：

| `PAY_PROVIDER` | 返回 `pay_params` | 观众端行为 |
| --- | --- | --- |
| `mock`（默认） | `{ provider: 'mock', pay_url: '/api/v1/recharge/mock-pay?order_no=...' }` | 弹「沙箱支付」确认框 → 调 mock-pay → 余额即时到账 |
| `wxpay`（微信 v3 Native） | `{ provider: 'wxpay', code_url: 'weixin://wxpay/...' }` | 弹窗展示付款码 + 一键复制，并每 3 秒轮询订单状态 |
| `alipay`（当面付） | `{ provider: 'alipay', qr_code: 'https://qr.alipay.com/...' }` | 同上（展示 + 复制 + 轮询） |

钱包页 `pages/wallet/wallet.vue` 已按这三种情况分流（`handlePay` / `pollStatus`）。

切换到真实收款只需填 `backend/.env`：

```ini
PAY_PROVIDER=wxpay        # 或 alipay
PAY_MOCK_ENABLED=false
# 微信 v3 必填
WX_APPID=
WX_MCHID=
WX_SERIAL_NO=
WX_PRIVATE_KEY_PATH=      # apiclient_key.pem 绝对路径
WX_NOTIFY_URL=            # 必须公网可访问的 https 回调
# 支付宝必填
ALIPAY_APP_ID=
ALIPAY_PRIVATE_KEY=
ALIPAY_NOTIFY_URL=
```

缺配置时 `POST /recharge` 返回 **503**，`detail` 会写明缺哪个环境变量；网关报错（签名失败、下游 4xx）返回 **502**。

已有回调入账逻辑：`src/core/payment.py::credit_recharge_order`，微信/支付宝回调路由在 `/api/v1/pay_callback/{wxpay,alipay}/callback`。

**后台剧目管理接口**（`frontend` 控制台「🎭 剧目管理」页使用）：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/v1/drama-admin/list` | 全量列表，支持 `keyword/status/page/size`，带 `purchase_count` |
| POST | `/api/v1/drama-admin` | 新建剧目 |
| PUT | `/api/v1/drama-admin/{id}` | 编辑（只传要改的字段） |
| POST | `/api/v1/drama-admin/{id}/status` | 上架/下架，body `{ status }`（`published/draft/offline`） |
| DELETE | `/api/v1/drama-admin/{id}` | 删除；已有解锁记录的剧目会被拒绝，需改为下架 |

---

## 六、微信小程序域名白名单（必做）

小程序**只允许 https**，且域名需 ICP 备案；`http` 与 IP 一律被拦。

1. 服务端上 https（nginx + 证书），域名如 `api.your-domain.com`
2. 小程序后台 → 开发管理 → 开发设置 → 服务器域名：
   - **request 合法域名**：`https://api.your-domain.com`
   - **uploadFile 合法域名**：`https://api.your-domain.com`（素材上传用）
   - **downloadFile 合法域名**：`https://api.your-domain.com`（成片/封面下载用，如需）
   - **video 播放域名**（videoSrc 组件）：`https://cdn.your-domain.com`（视频 CDN 需单独配）
3. 把 `utils/config.js` 的 `BASE_URL` 改成 https 域名
4. 开发阶段可用「微信开发者工具 → 详情 → 本地设置 → 勾选 *不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书*」，仅调试有效，上线必须配真实域名
5. 若后端接口和视频源在不同域名，两个都要加白名单，否则视频会黑屏

**真机联调（局域网）**

1. 手机与电脑同一 WiFi
2. `BASE_URL` 改成电脑局域网 IP（`ipconfig` 查 IPv4）
3. 后端启动时用 `--host 0.0.0.0`，否则手机连不上
4. Windows 防火墙放行 8000 端口（入站规则）
5. 小程序真机预览时仍需勾选「不校验合法域名」

---

## 七、页面清单

| 页面 | 路径 | 关键能力 |
|---|---|---|
| 登录 | `pages/login/login` | 表单登录、缓存 token 与 user_id、401 自动跳登录 |
| 短剧列表 | `pages/drama-list/drama-list` | 分页、下拉刷新、触底加载、错误分级提示 |
| 播放 | `pages/player/player` | 试看截断、未解锁遮罩、视频加载失败提示 |
| 我的钱包 | `pages/wallet/wallet` | 余额、收支明细分页、创建充值订单弹层 |
| 兑换码 | `pages/redeem/redeem` | 自动转大写、成功后展示到账额度 |
| 分销 | `pages/cps/cps` | 开通推广位、推广短链、佣金统计、降级提示 |
| 我的 | `pages/mine/mine` | 余额卡片、功能入口、退出登录 |
| 我的已购 | `pages/purchased/purchased` | 已解锁剧目列表（标题/封面/实付/解锁时间），点击可继续播放 |

> 底部 tabBar 已配置 3 个入口：**发现**（`drama-list`）、**钱包**（`wallet`）、**我的**（`mine`）。
> 跳转到这三个页面必须用 `uni.switchTab`，用 `navigateTo` 会失败。

---

## 八、约定与注意事项

1. **接口路径不带 `/api/v1`**：`utils/request.js` 统一拼 `BASE_URL + /api/v1 + 相对路径`，页面里别重复写前缀
2. 所有接口失败都会 `uni.showToast`，`401` 会清 token 并 `reLaunch` 到登录页
3. 分页统一 `{ page, size }`，后端返回 `{ list, total }`，列表页按「返回条数不足一页」判断到底
4. 本工程不依赖 uView / uni-ui，全部使用原生 `view / text / button / input`，导入即可运行
5. `manifest.json` 里 `mp-weixin.appid` 目前是 `touristappid`，接入正式小程序需换成真实 AppID

---

## 九、本地已跑通的验证结果（2026-11-23）

后端 `backend`（CWD 必须是 `backend`）+ 数据库 `127.0.0.1:5434 / postgres / root / dh_saas` 实测：

| 序号 | 接口 | 结果 |
|---|---|---|
| 1 | `POST /api/v1/auth/login`（admin / Admin@2026） | ✅ 返回 token |
| 2 | `GET /api/v1/auth/me` | ✅ id=1 |
| 3 | `GET /api/v1/wallet` | ✅ balance 正常返回 |
| 4 | `GET /api/v1/wallet_record?page=1&size=5` | ✅ `{list,total}` |
| 5 | `POST /api/v1/redeem/admin/generate` | ✅ 生成兑换码 |
| 6 | `POST /api/v1/redeem/use` | ✅ 兑换成功，返回加分/加容量 |
| 7 | `POST /api/v1/recharge` | ✅ 生成订单 `R********`，status=pending |
| 8 | `GET /api/v1/recharge?page=1&size=5` | ✅ 订单列表可分页 |
| 9 | `POST /api/v1/asset/upload` | ✅ 返回可访问 url（当前落本地存储） |
| 10 | `GET /api/v1/drama/list?status=published` | ✅ total=3，返回 3 部演示短剧 |
| 11 | `GET /api/v1/drama/{id}` | ✅ 详情带 `owned`、`free_preview_sec` |
| 12 | `GET /api/v1/pay/owned` | ✅ 解锁后返回 `[1,2]` |
| 13 | `POST /api/v1/pay/create`（免费剧目） | ✅ `paid=true`，生成 `DR****` 解锁单 |
| 14 | `POST /api/v1/pay/create`（¥9.9 剧目，余额 0） | ✅ 被拦下，返回 400「余额不足，需 ¥9.90，当前 ¥0.00」 |
| 15 | `POST /api/v1/pay/create`（充值后余额 50） | ✅ 扣款成功，余额 50 → 40.1；重复调用返回 `already_owned=true` 不重复扣款 |
| 16 | `GET /api/v1/pay/purchases` | ✅ 返回 2 条已购，含标题/实付/时间 |
| 17 | `GET /api/v1/cps/promoter|link|settle|stat` | ✅ 佣金按 rate 计算并累加余额 |

本次为跑通这条链路，后端与数据库同步做了以下修正（均已备份原文件）：

1. `src/models/subscription.py`、`src/models/redeem_code.py` 里的 `tenant_id` 由 `String` 改为 `Integer`，与 `User.tenant_id`（int）统一，否则 Postgres 报 `操作符不存在: character varying = integer`
2. 新建缺失表 `user_subscription`、`billing_record`，并把 `redeem_code` 按模型重建（原表是另一套字段，0 行数据，无损失）
3. `tenants` / `tenant` 各写入一条 `id=0` 的系统默认租户，满足 `recharge_orders.tenant_id` 外键
4. `routers/recharge_order.py` 的列表接口把 ORM 对象显式转成 dict，修复 `PydanticSerializationError`
5. `docker-compose.yml` 的 `minio` 服务补 `9005:9000`、`9006:9001` 宿主机端口映射，`ai_drama_minio` 已启动，`drama-assets` 桶已建
6. `backend` 根目录 41 个一次性脚本已归档到 `backend/scripts/_legacy_oneoff/`，根目录不再有散落的临时 py 文件
7. 新增 `src/models/drama.py`（`drama` / `drama_purchase` 两张表）、`src/routers/drama.py`、`src/schemas/drama.py`，实现观众端列表/详情/解锁/已购，并挂载到 `/api/v1`
8. `routers/wallet_record.py` 列表同样把 ORM 对象转 dict，修复钱包流水 500
9. 数据库表数从 47 增至 **49**（新增 `drama`、`drama_purchase`），并写入 3 部演示短剧；`docs/schema.sql` 与 `docs/Database-Schema.md` 已重生成

启动命令（验证时用的就是这个）：

```powershell
& "E:\Project\ai_drama_saas\.venv\Scripts\python.exe" -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```
（工作目录必须是 `E:\Project\ai_drama_saas\backend`，否则会加载到别的 `.env`）

### 支付 / 剧目管理 / 局域网 追加验证（同一轮）

| 序号 | 接口或能力 | 结果 |
|---|---|---|
| 18 | `POST /api/v1/recharge`（PAY_PROVIDER=mock） | ✅ 返回 `pay_params.provider=mock` 与 `pay_url` |
| 19 | `GET /api/v1/recharge/{order_no}/status` | ✅ pending → success，`pay_time` 正确回填 |
| 20 | `POST /api/v1/recharge/mock-pay?order_no=` | ✅ 余额 40.1 → 140.1，流水写入「模拟支付到账（开发沙箱）」 |
| 21 | `GET /api/v1/drama-admin/list` | ✅ total=3，带 `purchase_count`（剧目1/2 各 1） |
| 22 | `POST /api/v1/drama-admin` | ✅ 新建 id=4、status=draft |
| 23 | `PUT /api/v1/drama-admin/{id}` | ✅ 改名 + 改排序生效，未传字段保持原值 |
| 24 | `POST /api/v1/drama-admin/{id}/status` | ✅ draft → published |
| 25 | `GET /api/v1/drama-admin/list?keyword=联调` | ✅ 关键词命中 total=1 |
| 26 | `DELETE /api/v1/drama-admin/{id}` | ✅ 无解锁记录可删；id=2（已有解锁）被拒绝并提示改下架 |
| 27 | `pwsh -File scripts\lan-dev.ps1` | ✅ 自动识别 192.168.18.204，以 0.0.0.0:8000 起服务 |
| 28 | `GET http://192.168.18.204:8000/healthz` | ✅ `{"status":"ok"}`（局域网 IP 可访问） |
| 29 | `OPTIONS /api/v1/drama/list` + `Origin: http://192.168.18.204:5173` | ✅ 200，ACAO 回显该私网来源 |
| 30 | `frontend` `npm run build` | ✅ 构建通过，`Drama-*.js` 正常分包 |

本轮顺带修的问题：

1. `drama` 表 id 序列未随种子数据推进 → 后台新建撞 `drama_pkey`。已修正库内序列，并在 `docs/schema.sql` 第 3 节加 `setval`，空库回放验证新插入 id=4 正常。
2. `.env` 只有 `MINIO_ROOT_USER/PASSWORD`，而代码读 `MINIO_ACCESS_KEY/SECRET_KEY`，导致启动报「Secret key must not be empty」。已补齐两个字段。
3. CORS 只放行本机地址 → 手机 H5 调试必被拦。已加 `CORS_ORIGIN_REGEX` 放行私网任意端口。

### 注册能力与钱包约束修复（2026-11-24）

| 序号 | 用例 | 结果 |
|---|---|---|
| 31 | `POST /api/v1/auth/register`（tester01 / Test@2026abc） | ✅ 返回 token + user_id，钱包余额 0，绑定「普通用户」角色 |
| 32 | 用返回的 token 调 `/auth/me`、`/wallet`、`/drama/list` | ✅ 均可访问，与 admin 数据隔离 |
| 33 | 新注册账号充值 5 元 → 解锁 ¥9.9 剧目 | ✅ 余额不足被正确拦截 400「余额不足，需 ¥9.90，当前 ¥5.00」 |
| 34 | 重复用户名 | ✅ 409「该用户名已被占用」 |
| 35 | 纯数字密码 / 纯字母密码 | ✅ 422「密码必须同时包含字母和数字」 |
| 36 | 中文用户名 / 2 位用户名 | ✅ 422 校验失败 |
| 37 | 数字开头用户名 | ✅ 422「用户名必须以字母开头」 |
| 38 | 密码含空格 | ✅ 422「密码不能包含空格」 |

顺带修的真 bug（新一轮）：

1. `wallet` 表 `tenant_id` 被单独建了唯一索引 → 同一租户只能有一个钱包，第二个用户注册/充值全部 500。已改为 `UNIQUE (tenant_id, user_id)`，`models/wallet.py` 同步加 `__table_args__`，`docs/schema.sql` 重新导出。
2. 注册时给 `Wallet` 传了 `frozen / total_recharge / total_consume` 三个构造参数，但模型里没有这三个字段（DB 有列但 ORM 未映射）→ `TypeError`。已只传 `tenant_id / user_id / balance`。

uniapp 新增 `pages/register/register.vue`（前端同样做一遍用户名/密码规则校验，错误按 409/422/429 分类提示），登录页底部加「还没有账号？立即注册」入口。

### 「我的」页与余额不足引导（2026-11-24）

`pages/mine/mine.vue`：
- 头像区新增用户 ID 与「管理员」徽标（数据来自 `GET /auth/me` 的 `id` / `is_superuser`），`onShow` 与下拉刷新都会重新拉一次；
- 退出登录改为二次确认弹窗，确认后清 `token` / `username` / **`user_id`** 三项缓存再跳登录页（之前漏清 user_id，换账号后充值下单会带上一个别人的 user_id）。

`pages/player/player.vue`：
- 解锁失败时先判断 `detail` 是否含「余额不足」，命中则弹「余额不足 / 去充值 / 再想想」，点「去充值」用 `uni.switchTab` 跳到钱包页（wallet 是 tabBar 页面，`navigateTo` 会失败）；
- 其他错误（剧目不存在、接口 404、网络）仍走原来的提示分支。

实测（viewer 账号，余额 0.2）：

| 序号 | 用例 | 结果 |
|---|---|---|
| 39 | `GET /auth/me`（viewer） | ✅ id=2 is_superuser=false，供「我的」页显示 |
| 40 | 解锁 ¥19.9《夜色沉沦》 | ✅ 成功，余额 20.1 → 0.2 |
| 41 | 重复解锁已购剧目 | ✅ `already_owned`，不重复扣款 |
| 42 | 后台建 ¥99 剧目后用 viewer 解锁 | ✅ 400 `余额不足，需 ¥99.00，当前 ¥0.20`，前端命中「去充值」分支 |
| 43 | 测试剧目删除 | ✅ 后台删除成功，drama 回到 3 条 |

> 备注：`wallet.balance` 是 double 类型，扣款后会出现 `0.200000000000003` 这样的浮点尾巴，展示层 `toFixed(2)` 已掩盖。要彻底消除建议后续把金额列改 `NUMERIC(12,2)`（涉及全链路改造，未在本轮执行）。

### 金额精度改造 + 合规标识（2026-11-24）

`wallet.balance` 等 15 个金额列已从 `double` 改为 `NUMERIC(12,2)`，后端全部金额运算改用 `Decimal`（详见 `docs/Money-Precision.md`）。
对观众端的影响：接口返回的金额不再有浮点尾巴，`0.200000000000003` 这类值会稳定显示为 `0.2`，前端 `toFixed(2)` 继续有效。

`pages/player/player.vue` 新增合规标识：
- 播放页左上角显示「AI」角标 + 标识文案（来自剧目详情的 `ai_generated` / `ai_label_text`）；
- 顶部展示剧名、简介，剧目有备案号时在简介下方显示「备案号：xxx」。

`pages/drama-list/drama-list.vue` 新增封面角标：
- 封面左下角显示白色「AI」小标签，`ai_generated === false` 的剧目自动不显示。

实测（沿用 admin/viewer 两个账号）：

| 序号 | 用例 | 结果 |
|---|---|---|
| 44 | 后台余额 140.1 连加 10 次 0.1 | ✅ 141.1，逐位精确（旧实现为 141.09999999999997） |
| 45 | 再扣 1.00 回滚 | ✅ 回到 140.1 精确一致 |
| 46 | 充值 10 元 → mock-pay | ✅ 余额 10.20，接口返回 `10.2` 无尾巴 |
| 47 | 解锁 ¥0.33 测试剧目 | ✅ 余额 9.87，扣款精确 |
| 48 | `check_wallet_consistency.py` 账实核对 | ✅ 2 个钱包余额、流水累计、末条 balance_after 全部一致 |
| 49 | 观众端详情 `GET /drama/1` | ✅ 返回 `ai_generated=true`、`ai_label_text=本剧由AI生成`、`filing_no=网剧审字（2026）第001号` |
| 50 | 观众端列表 `GET /drama/list` | ✅ 每条含 `ai_generated`，供封面角标判断 |
| 51 | 后台合规看板 `GET /drama-admin/compliance/summary` | ✅ published=3 / complete=1 / 缺备案号=2 / 缺授权=2 |
| 52 | 严格模式上架无备案号剧目 | ✅ 400 明确拒绝（`.env` 置 `COMPLIANCE_STRICT=true` 后验证，验完已还原） |
| 53 | 水印环境自检 `GET /compliance/watermark/check` | ✅ ffmpeg 9.0.2 / 字体 `msyhbd.ttc` / 临时目录可写 |
| 54 | 本地源叠标（720x1280 / 5s） | ✅ 1.5s 完成，抽帧中文标识清晰可读 |
| 55 | 远程源叠标（w3.org trailer 854x480 / 52.2s） | ✅ 7.0s 完成 |
| 56 | 成品入 MinIO 素材桶 + 匿名直链读取 | ✅ `200 video/mp4`，地址形如 `/storage/drama-assets/watermark/<hash>.mp4` |
| 57 | `apply=true` 回写成片地址 | ✅ 库内 `final_video_url` 更新，合规备注追加处理时间 |
| 58 | MinIO 源二次叠标 / 批量接口 / 四类错误分支 | ✅ 全部符合预期，同位置重复叠标返回重影提示 |
| 59 | 渲染链尾 `watermark_after_render`（开关 on/off） | ✅ 开启产出 `_ai.mp4`，关闭原样返回 |
| 60 | 后台「叠AI标」弹窗 + `npm run build` | ✅ Drama chunk 17.14 kB |

> 水印相关细节见 `docs/Compliance.md` 第 6、7 节。

### 播放地址签发（2026-11-24）

把「前端直接拿 `/storage/...` 拉片」改成「先要签名地址，字节流走 CDN/对象存储直链」，
应用彻底退出视频传输路径。详见 `docs/Play-URL.md`。

| # | 验证项 | 结果 |
|---|---|---|
| 61 | `GET /drama/{id}/play-url`（外链剧目） | ✅ `mode=external`，地址原样返回 |
| 62 | 对象存储剧目 | ✅ `mode=presigned`，`expires_in=14400` |
| 63 | 签名地址可直接拉流 | ✅ `Range: bytes=0-1023` → **206**，`content-type: video/mp4` |
| 64 | CDN 形态 + A 型鉴权 | ✅ `cdn.example.com/...?auth_key=...`，md5 可复算一致 |
| 65 | 播放地址 ETag / 条件请求 | ✅ `304`、`body=0B` |
| 66 | 不存在的剧目 | ✅ 404 |
| 67 | 观众端 `player.vue` 接入 | ✅ 优先用 play-url 拿签名地址；解锁后重新签发（详情公开化后已取消「回退到详情里的地址」） |

### 边缘缓存（2026-11-24）

把列表/详情拆成「游客可读的公共内容」+「登录才有的用户态」，让 CDN 能缓存前者。
详见 `docs/Edge-Cache.md`。

| # | 验证项 | 结果 |
|---|---|---|
| 68 | 匿名读 `/drama/list`、`/drama/{id}` | ✅ 均 200 |
| 69 | admin / viewer / 匿名三方取同一 URL | ✅ 字节完全相同（1146B），ETag 一致 |
| 70 | 列表 `Cache-Control` | ✅ `public, max-age=30, s-maxage=60, stale-while-revalidate=300` |
| 71 | 详情 `Cache-Control` | ✅ `public, max-age=30, s-maxage=120, stale-while-revalidate=600` |
| 72 | 公开详情不含成片地址 / 不含 owned | ✅ 字段只剩展示项 11 个 |
| 73 | 新增 `GET /drama/{id}/state` | ✅ 需登录，`private`，返回 `owned` |
| 74 | 匿名取 `state` / `play-url` | ✅ 401 |
| 75 | 404 响应 | ✅ `Cache-Control: no-store` |
| 76 | 下架剧目（status=draft）详情 | ✅ 404，公众不可枚举；还原后 200 |
| 77 | `Vary` 头 | ✅ 只有 `Origin`，不含 `Authorization` |
| 78 | 观众端 `player.vue` 改造 | ✅ owned 走 `/state`，播放地址只认 play-url（不再回退详情里的地址） |

### 用户态成本压降（2026-11-24）

`state` / `play-url` 不可上 CDN，改用「少调用」而不是「可缓存」。详见 `docs/Edge-Cache.md` 第 7 节。

| # | 验证项 | 结果 |
|---|---|---|
| 79 | `GET /pay/entitlements` 一次返回全量解锁包 | ✅ `owned=[1,2]`、`free=[1]`，`private, max-age=300` |
| 80 | entitlements 幂等 + ETag / 304 | ✅ 字节一致、`304` 空体 |
| 81 | `play-url` 重复签发 | ✅ 同一地址，首次 28.5ms → 二次 **5.4ms** |
| 82 | 签名缓存 TTL | ✅ `14100s`（= 14400 − 300），不会返回已过期地址 |
| 83 | 购买后缓存失效 | ✅ `bump_namespace("owned")` 立即重算 |
| 84 | `player.vue` 四级兜底取解锁态 | ✅ 本地全量包 → 远端全量包 → 单集 state → 已购列表 |
| 85 | `player.vue` 本地缓存签名地址 | ✅ 提前 60 秒失效，购买后主动清缓存 |

> 上一版遗留的浮点问题已在本次改造中彻底解决，`docs/schema.sql` 已重新导出并空库回放通过（49 表 / 367 字段）。
