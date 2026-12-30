import axios from "axios";
import { useUserStore } from "@/stores/user";
import { ElMessage } from "element-plus";

const service = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "/api/v1",
  timeout: 15000,
});

// 公开接口: 不带 Bearer, 否则陈旧 token 会被后端当无效凭据 → 401
const PUBLIC_PATHS = ["/auth/login", "/auth/register", "/auth/send-code", "/auth/register-config"];

// 请求拦截：自动带上token
service.interceptors.request.use(
  (config) => {
    const url = config.url ?? "";
    if (PUBLIC_PATHS.some((p) => url.includes(p))) {
      return config;
    }
    const userStore = useUserStore();
    if (userStore.token) {
      config.headers.Authorization = `Bearer ${userStore.token}`;
    }
    return config;
  },
  (err) => Promise.reject(err)
);

// 响应拦截：401自动登出跳转登录
service.interceptors.response.use(
  (res) => res.data,
  (err) => {
    if (err.response?.status === 401) {
      // ★ 别 logout + location.href 硬刷 —— 那就是"定时刷新"的真身.
      //   已经在 /login 上就原地躺着; 不在才软跳, 而且不擦 token(让守卫去判)
    } else {
      ElMessage.error(err.response?.data?.detail || "请求失败");
    }
    return Promise.reject(err);
  }
);

export default service;