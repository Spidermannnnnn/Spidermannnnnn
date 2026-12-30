import axios from "axios";
const instance = axios.create({
  // 走 Vite 代理，不硬编码后端端口
  baseURL: import.meta.env.VITE_API_BASE ?? "/api/v1",
  timeout: 30000
});
instance.interceptors.request.use(cfg => {
  return cfg;
});
instance.interceptors.response.use(r => r, err => {
  console.error(err);
  return Promise.reject(err);
});
export default instance;

