/**
 * 全局接口配置
 * 后端 API 端口 8100，Web 代理 8080
 * 业务路径统一前缀 /api/v1
 */

const PORT = '8080'
const MANUAL_LAN_BASE_URL = 'http://192.168.18.204:8080'
const PROD_BASE_URL = ''

function resolveBaseUrl() {
  try {
    const saved = uni.getStorageSync('API_BASE_URL')
    if (saved) return String(saved).replace(/\/$/, '')
  } catch (e) {}
  if (PROD_BASE_URL) return PROD_BASE_URL
  // #ifdef H5
  try {
    const host = window.location.hostname
    if (host && host !== 'localhost' && host !== '127.0.0.1') {
      return 'http://' + host + ':' + PORT
    }
  } catch (e) {}
  // #endif
  // #ifndef H5
  return MANUAL_LAN_BASE_URL
  // #endif
  return 'http://127.0.0.1:' + PORT
}

const BASE_URL = resolveBaseUrl()
const API_PREFIX = '/api/v1'

export default {
  BASE_URL,
  API_PREFIX,
  API: BASE_URL + API_PREFIX,
  TIMEOUT: 15000
}