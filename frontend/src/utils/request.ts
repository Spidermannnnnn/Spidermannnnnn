import axios from "axios"

const baseURL = import.meta.env.VITE_API_BASE ?? import.meta.env.VITE_API_BASE_URL ?? ""

/** 统一 axios 实例（带 token） */
const request = axios.create({ baseURL: `${baseURL}/api/v1`, timeout: 15000 })

request.interceptors.request.use((cfg) => {
  const token = localStorage.getItem("token")
  if (token) cfg.headers.Authorization = `Bearer ${token}`
  return cfg
})

request.interceptors.response.use(
  (res) => res.data,
  (err) => {
    if (err?.response?.status === 401) {
      /* 别在这儿擦 token, 交给守卫 */
      // ★ 别 window.location.href 硬刷整页 —— 那就是"页面定时刷新"的实锤.
      //   已经在登录页就原地躺着, 让调用方 catch 去喊; 不在才软跳.
      if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
        // 软跳, 不 reload
        import("vue-router").then((m) => { try { m.default?.push?.("/login") } catch (_) {} }).catch(() => {})
      }
    }
    return Promise.reject(err)
  }
)

/** OAuth2 密码模式登录（必须是 form-urlencoded，发 JSON 必 401） */
export function login(username: string, password: string) {
  const body = new URLSearchParams()
  body.append("grant_type", "password")
  body.append("username", username)
  body.append("password", password)
  return axios.post(`${baseURL}/api/v1/auth/login`, body, {
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  })
}

export default request
