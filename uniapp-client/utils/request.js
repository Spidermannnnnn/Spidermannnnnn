import config from './config.js'

const TOKEN_KEY = 'token'
const USERNAME_KEY = 'username'

export function getToken() {
  return uni.getStorageSync(TOKEN_KEY) || ''
}

export function setLogin(token, username) {
  uni.setStorageSync(TOKEN_KEY, token || '')
  uni.setStorageSync(USERNAME_KEY, username || '')
}

export function clearLogin() {
  uni.removeStorageSync(TOKEN_KEY)
  uni.removeStorageSync(USERNAME_KEY)
}

// 把对象转成 a=1&b=2 形式，用于 OAuth2 表单登录
export function toFormString(obj) {
  return Object.keys(obj)
    .filter((k) => obj[k] !== undefined && obj[k] !== null)
    .map((k) => encodeURIComponent(k) + '=' + encodeURIComponent(obj[k]))
    .join('&')
}

function resolveUrl(url) {
  if (/^https?:\/\//.test(url)) return url
  return config.API + url
}

function handleUnauthorized() {
  clearLogin()
  uni.showToast({ title: '登录已失效，请重新登录', icon: 'none' })
  setTimeout(() => {
    uni.reLaunch({ url: '/pages/login/login' })
  }, 600)
}

function errorText(res) {
  const body = res.data
  if (!body) return '请求失败(' + res.statusCode + ')'
  const detail = body.detail || body.msg || body.message
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => d.msg || '').join('；') || '请求参数有误'
  return '请求失败(' + res.statusCode + ')'
}

/**
 * 统一请求封装
 * @param {Object} options { url, method, data, header, auth, showError }
 */
export function request(options) {
  const opt = options || {}
  const method = (opt.method || 'GET').toUpperCase()
  const needAuth = opt.auth !== false

  return new Promise((resolve, reject) => {
    const header = Object.assign({ 'Content-Type': 'application/json' }, opt.header || {})
    if (needAuth) {
      const token = getToken()
      if (token) header.Authorization = 'Bearer ' + token
    }

    uni.request({
      url: resolveUrl(opt.url),
      method: method,
      data: opt.data || {},
      header: header,
      timeout: config.TIMEOUT,
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data)
          return
        }
        if (res.statusCode === 401) {
          handleUnauthorized()
          reject(res)
          return
        }
        const msg = errorText(res)
        if (opt.showError !== false) uni.showToast({ title: msg, icon: 'none' })
        reject(res)
      },
      fail(err) {
        if (opt.showError !== false) uni.showToast({ title: '网络异常，请检查后端服务', icon: 'none' })
        reject(err)
      }
    })
  })
}

export function get(url, data, options) {
  return request(Object.assign({ url: url, method: 'GET', data: data || {} }, options || {}))
}

export function post(url, data, options) {
  return request(Object.assign({ url: url, method: 'POST', data: data || {} }, options || {}))
}

// OAuth2PasswordRequestForm 专用：表单编码提交
export function postForm(url, data, options) {
  return request(
    Object.assign(
      {
        url: url,
        method: 'POST',
        data: toFormString(data || {}),
        header: { 'Content-Type': 'application/x-www-form-urlencoded' }
      },
      options || {}
    )
  )
}

/**
 * 文件上传（uni.uploadFile）
 * @param {String} filePath 本地临时路径
 * @param {String} url 相对路径，如 /asset/upload
 * @param {Object} formData 额外表单字段
 */
export function upload(filePath, url, formData) {
  return new Promise((resolve, reject) => {
    const header = {}
    const token = getToken()
    if (token) header.Authorization = 'Bearer ' + token

    uni.uploadFile({
      url: resolveUrl(url),
      filePath: filePath,
      name: 'file',
      formData: formData || {},
      header: header,
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          try {
            resolve(JSON.parse(res.data))
          } catch (e) {
            resolve(res.data)
          }
          return
        }
        if (res.statusCode === 401) {
          handleUnauthorized()
          reject(res)
          return
        }
        let msg = '上传失败'
        try {
          const body = JSON.parse(res.data)
          msg = body.detail || body.msg || msg
        } catch (e) {}
        uni.showToast({ title: msg, icon: 'none' })
        reject(res)
      },
      fail(err) {
        reject(err)
      }
    })
  })
}

export default { request, get, post, postForm, upload, getToken, setLogin, clearLogin }
