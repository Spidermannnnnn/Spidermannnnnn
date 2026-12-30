export interface LoginForm {
  username: string;
  password: string;
}

export interface RegisterForm {
  username: string;
  password: string;
  contact?: string;
  code?: string;
}

export interface RegisterConfig {
  captcha_enabled: boolean;
  code_ttl: number;
  resend_interval: number;
}

export interface TokenResp {
  access_token: string;
  token_type: string;
  username: string;
  is_superuser: boolean;
}

export interface RegisterResp {
  access_token: string;
  token_type: string;
  username: string;
  user_id: number;
  is_superuser: boolean;
  msg: string;
}

