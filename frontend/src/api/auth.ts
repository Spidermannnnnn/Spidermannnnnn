﻿﻿﻿﻿import request from "./request";
import type { LoginForm, RegisterForm, RegisterResp, RegisterConfig, TokenResp } from "@/types/auth";

export function loginApi(data: LoginForm) {
  const formData = new URLSearchParams();
  formData.append("grant_type", "password");
  formData.append("username", data.username);
  formData.append("password", data.password);
  return request.post<TokenResp>("/auth/login", formData, {
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  });
}

export function registerApi(data: RegisterForm) {
  return request.post<RegisterResp>("/auth/register", data);
}

export function sendCodeApi(contact: string) {
  return request.post<{ msg: string; dev_code?: string }>("/auth/send-code", { contact });
}

export function getRegisterConfigApi() {
  return request.get<RegisterConfig>("/auth/register-config");
}

export function meApi() {
  return request.get<{ id: number; username: string; is_superuser: boolean }>("/auth/me");
}
