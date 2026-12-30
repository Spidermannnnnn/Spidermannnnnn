import { defineStore } from "pinia";
import { ref } from "vue";
import { loginApi, registerApi, meApi } from "@/api/auth";
import type { LoginForm, RegisterForm } from "@/types/auth";

export const useUserStore = defineStore("user", () => {
  const token = ref<string>("");
  const username = ref<string>("");
  const is_superuser = ref<boolean>(false);

  const _persist = (accessToken: string, name: string, superuser = false) => {
    token.value = accessToken;
    username.value = name;
    is_superuser.value = superuser;
    localStorage.setItem("token", token.value);
    localStorage.setItem("username", name);
    localStorage.setItem("is_superuser", superuser ? "1" : "0");
  };

  const login = async (form: LoginForm) => {
    const res = await loginApi(form);
    _persist(res.access_token, res.username, !!res.is_superuser);
  };

  const register = async (form: RegisterForm) => {
    const res = await registerApi(form);
    _persist(res.access_token, res.username, !!res.is_superuser);
  };

  // 用当前 token 回填最新身份（权限/超管标识）
  const fetchMe = async () => {
    if (!token.value) return;
    try {
      const me = await meApi();
      username.value = me.username;
      is_superuser.value = !!me.is_superuser;
      localStorage.setItem("username", me.username);
      localStorage.setItem("is_superuser", me.is_superuser ? "1" : "0");
    } catch {
      // 401 已由 request 拦截器处理；其余异常保持现状
    }
  };

  const logout = () => {
    token.value = "";
    username.value = "";
    is_superuser.value = false;
    localStorage.removeItem("token");
    localStorage.removeItem("username");
    localStorage.removeItem("is_superuser");
  };

  // 初始化从 localStorage 加载，放在 store 内部，不要在 main.ts 里调用
  const loadToken = () => {
    const t = localStorage.getItem("token");
    if (t) token.value = t;
    username.value = localStorage.getItem("username") || "";
    is_superuser.value = localStorage.getItem("is_superuser") === "1";
    if (token.value) fetchMe().catch(() => { /* me 炸了也别把刚登进来的 token 擦掉 */ });
  };
  loadToken();

  return { token, username, is_superuser, login, register, logout, fetchMe };
});
