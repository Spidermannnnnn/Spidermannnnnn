import { get, post, postForm, upload } from '@/utils/request.js'

/**
 * 接口清单
 * 说明：
 *   [已对接] 后端已实现且已挂载，可直接调用
 *   [待后端] 后端尚未实现或未挂载，调用会 404，前端已做降级提示
 */

/* ---------------- 登录 / 用户 [已对接] ---------------- */
export const authApi = {
  // POST /api/v1/auth/login  （OAuth2PasswordRequestForm，表单提交）
  login(username, password) {
    return postForm('/auth/login', {
      username: username,
      password: password,
      grant_type: 'password'
    })
  },
  // GET /api/v1/auth/me
  me() {
    return get('/auth/me')
  },
  // POST /api/v1/auth/register  { username, password } → { access_token, user_id, username }
  // 校验规则：用户名 3~20 位、字母开头、只能字母数字下划线；密码 ≥8 位且含字母+数字
  register(username, password) {
    return post('/auth/register', { username: username, password: password }, { showError: false })
  }
}

/* ---------------- 钱包 [已对接] ---------------- */
export const walletApi = {
  // GET /api/v1/wallet
  detail() {
    return get('/wallet')
  },
  // GET /api/v1/wallet_record?page=&size=
  records(page, size) {
    return get('/wallet_record', { page: page || 1, size: size || 10 })
  }
}

/* ---------------- 兑换码充值 [已对接] ---------------- */
export const redeemApi = {
  // POST /api/v1/redeem/use  { code }
  use(code) {
    return post('/redeem/use', { code: String(code || '').trim().toUpperCase() })
  }
}

/* ---------------- 充值下单 [已对接] ---------------- */
export const rechargeApi = {
  // POST /api/v1/recharge  { tenant_id, user_id, amount, pay_method }
  // 返回订单字段 + pay_params（provider=mock/wxpay/alipay）
  create(payload) {
    return post('/recharge', payload, { showError: false })
  },
  // GET /api/v1/recharge?page=&size=
  list(page, size) {
    return get('/recharge', { page: page || 1, size: size || 10 })
  },
  // GET /api/v1/recharge/{order_no}/status → { order_no, status, amount, pay_time }
  status(orderNo) {
    return get('/recharge/' + encodeURIComponent(orderNo) + '/status')
  },
  // POST /api/v1/recharge/mock-pay?order_no=  仅开发沙箱通道可用
  mockPay(orderNo) {
    return post('/recharge/mock-pay?order_no=' + encodeURIComponent(orderNo), {}, { showError: false })
  }
}

/* ---------------- 剧目 / 播放 / 解锁 [已对接] ---------------- */
export const contentApi = {
  // GET /api/v1/drama/list?status=published&page=&size=  → { list, total, page, size }
  dramaList(params) {
    return get('/drama/list', params)
  },
  // GET /api/v1/drama/{id} → 公开详情（标题/封面/简介/价格/试看时长/AI 标识）
  // 注意：公开接口不含 owned 与成片地址，用户态走 dramaState，播放地址走 dramaPlayUrl
  dramaDetail(id) {
    return get('/drama/' + id)
  },
  // GET /api/v1/drama/{id}/state → { owned, price, free_preview_sec, ai_generated }
  // 需登录；单集粒度。**优先用 payEntitlements 全量包**，这个接口只做兜底
  dramaState(id) {
    return get('/drama/' + id + '/state', null, { showError: false })
  },
  // GET /api/v1/pay/entitlements → { user_id, username, owned_drama_ids, purchased_drama_ids, free_drama_ids }
  // 启动时取一次、本地缓存，把「每进一集查一次」变成纯本地判断
  payEntitlements() {
    return get('/pay/entitlements', null, { showError: false })
  },
  // GET /api/v1/pay/owned → 返回已解锁剧目 id 数组，例如 [1, 2]
  payOwned() {
    return get('/pay/owned')
  },
  // POST /api/v1/pay/create { drama_id } → { paid, already_owned, balance, order_no }
  // 余额不足时后端返回 400 + detail（前端在 player 页统一提示）
  payCreate(dramaId, options) {
    return post('/pay/create', { drama_id: dramaId }, options || { showError: false })
  },
  // GET /api/v1/pay/purchases → 我的已购列表 [{ drama_id, title, cover, amount, order_no, created_at }]
  purchases() {
    return get('/pay/purchases')
  },
  // GET /api/v1/drama/{id}/play-url → { url, mode, expires_in, owned, free_preview_sec }
  // 用途：拿短时效播放地址（CDN 或对象存储预签名直链），播放字节流不经过应用服务
  // mode 取值：cdn / presigned / external / local / fallback / none
  dramaPlayUrl(id) {
    return get('/drama/' + id + '/play-url', null, { showError: false })
  }
}

/* ---------------- 分销 CPS [已对接] ---------------- */
export const cpsApi = {
  // POST /api/v1/cps/promoter { tenant_id, user_id, rate }
  createPromoter(payload) {
    return post('/cps/promoter', payload)
  },
  // POST /api/v1/cps/link { promoter_id, target_script_id }
  createLink(payload) {
    return post('/cps/link', payload)
  },
  // GET /api/v1/cps/stat?promoter_id=
  stat(promoterId) {
    return get('/cps/stat', { promoter_id: promoterId })
  }
}

/* ---------------- 素材上传 [已对接] ---------------- */
export const assetApi = {
  // GET /api/v1/asset/list
  list(params) {
    return get('/asset/list', params)
  },
  // POST /api/v1/asset/upload  (multipart, 字段名 file)
  upload(filePath) {
    return upload(filePath, '/asset/upload')
  }
}

export default {
  authApi,
  walletApi,
  redeemApi,
  rechargeApi,
  contentApi,
  cpsApi,
  assetApi
}
