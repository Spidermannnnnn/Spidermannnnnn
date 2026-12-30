<template>
  <div class="login-wrap">
    <div class="login-card">
      <h2>注册新账号</h2>
      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-width="90px"
        @submit.prevent
      >
        <el-form-item label="账号" prop="username">
          <el-input v-model="form.username" placeholder="字母开头，3-20 位字母/数字/下划线" />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input v-model="form.password" type="password" show-password placeholder="8-64 位，须同时包含字母和数字" />
        </el-form-item>
        <el-form-item label="确认密码" prop="confirm">
          <el-input v-model="form.confirm" type="password" show-password placeholder="再次输入密码" />
        </el-form-item>

        <template v-if="cfg.captcha_enabled">
          <el-form-item label="联系方式" prop="contact">
            <el-input v-model="form.contact" placeholder="邮箱或手机号" />
          </el-form-item>
          <el-form-item label="验证码" prop="code">
            <div class="code-row">
              <el-input v-model="form.code" placeholder="6 位验证码" maxlength="6" />
              <el-button
                class="code-btn"
                :disabled="countdown > 0"
                @click="handleSendCode"
              >
                {{ countdown > 0 ? `${countdown}s 后重发` : "获取验证码" }}
              </el-button>
            </div>
          </el-form-item>
        </template>

        <el-form-item>
          <el-checkbox v-model="agreed">我已阅读并同意</el-checkbox>
          <router-link to="/terms">《用户协议》</router-link>
          与
          <router-link to="/privacy">《隐私政策》</router-link>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" class="btn-register" :loading="loading" @click="handleRegister">
            注册并登录
          </el-button>
        </el-form-item>
      </el-form>
      <p class="login-link">
        已有账号？<router-link to="/login">直接登录</router-link>
      </p>
      <p class="icp">ICP备案号：待填写</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted, onUnmounted } from "vue";
import { useRouter } from "vue-router";
import { ElMessage, type FormInstance, type FormRules } from "element-plus";
import { useUserStore } from "@/stores/user";
import { sendCodeApi, getRegisterConfigApi } from "@/api/auth";
import type { RegisterConfig } from "@/types/auth";

const router = useRouter();
const userStore = useUserStore();

const formRef = ref<FormInstance>();
const loading = ref(false);
const agreed = ref(false);
const countdown = ref(0);
let timer: ReturnType<typeof setInterval> | null = null;

const cfg = ref<RegisterConfig>({ captcha_enabled: false, code_ttl: 300, resend_interval: 60 });

const form = reactive({
  username: "",
  password: "",
  confirm: "",
  contact: "",
  code: "",
});

const EMAIL_RE = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;
const PHONE_RE = /^1[3-9]\d{9}$/;

const validateUsername = (_: unknown, value: string, callback: (err?: string) => void) => {
  const v = (value || "").trim();
  if (!v) return callback("请输入账号");
  if (!v.isascii()) return callback("用户名只能用字母、数字、下划线");
  if (!/^[A-Za-z][A-Za-z0-9_]{2,19}$/.test(v))
    return callback("须以字母开头，3-20 位字母、数字或下划线");
  callback();
};

const validatePassword = (_: unknown, value: string, callback: (err?: string) => void) => {
  if (!value) return callback("请输入密码");
  if (/\s/.test(value)) return callback("密码不能包含空格");
  if (value.length < 8 || value.length > 64) return callback("密码长度须为 8-64 位");
  if (!/[A-Za-z]/.test(value) || !/\d/.test(value))
    return callback("密码必须同时包含字母和数字");
  callback();
};

const validateConfirm = (_: unknown, value: string, callback: (err?: string) => void) => {
  if (!value) return callback("请再次输入密码");
  if (value !== form.password) return callback("两次输入的密码不一致");
  callback();
};

const validateContact = (_: unknown, value: string, callback: (err?: string) => void) => {
  if (!cfg.value.captcha_enabled) return callback();
  const v = (value || "").trim();
  if (!EMAIL_RE.test(v) && !PHONE_RE.test(v)) return callback("请输入正确的邮箱或手机号");
  callback();
};

const validateCode = (_: unknown, value: string, callback: (err?: string) => void) => {
  if (!cfg.value.captcha_enabled) return callback();
  if (!value) return callback("请输入验证码");
  if (!/^\d{6}$/.test(value)) return callback("验证码为 6 位数字");
  callback();
};

const rules: FormRules = {
  username: [{ validator: validateUsername, trigger: "blur" }],
  password: [{ validator: validatePassword, trigger: "blur" }],
  confirm: [{ validator: validateConfirm, trigger: "blur" }],
  contact: [{ validator: validateContact, trigger: "blur" }],
  code: [{ validator: validateCode, trigger: "blur" }],
};

const startCountdown = (seconds: number) => {
  countdown.value = seconds;
  if (timer) clearInterval(timer);
  timer = setInterval(() => {
    countdown.value -= 1;
    if (countdown.value <= 0 && timer) {
      clearInterval(timer);
      timer = null;
    }
  }, 1000);
};

const handleSendCode = async () => {
  const contact = (form.contact || "").trim();
  if (!EMAIL_RE.test(contact) && !PHONE_RE.test(contact)) {
    ElMessage.warning("请先填写正确的邮箱或手机号");
    return;
  }
  try {
    const res = await sendCodeApi(contact);
    ElMessage.success(res.msg || "验证码已发送");
    if (res.dev_code) {
      form.code = res.dev_code;
      ElMessage.info(`开发桩验证码：${res.dev_code}`);
    }
    startCountdown(cfg.value.resend_interval || 60);
  } catch (e) {
    console.error(e);
  }
};

const handleRegister = async () => {
  if (!formRef.value) return;
  try {
    await formRef.value.validate();
  } catch {
    return;
  }
  if (!agreed.value) {
    ElMessage.warning("请先阅读并勾选用户协议与隐私政策");
    return;
  }
  loading.value = true;
  try {
    await userStore.register({
      username: form.username.trim(),
      password: form.password,
      contact: cfg.value.captcha_enabled ? form.contact.trim() : undefined,
      code: cfg.value.captcha_enabled ? form.code.trim() : undefined,
    });
    ElMessage.success("注册成功，已自动登录");
    router.push("/dashboard");
  } catch (e) {
    console.error(e);
  } finally {
    loading.value = false;
  }
};

onMounted(async () => {
  try {
    cfg.value = await getRegisterConfigApi();
  } catch (e) {
    console.error("注册配置拉取失败，按关闭验证码处理", e);
  }
});

onUnmounted(() => {
  if (timer) clearInterval(timer);
});
</script>

<style scoped>
.login-wrap {
  width: 100vw;
  height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #f0f2f5;
}
.login-card {
  width: 400px;
  padding: 32px;
  background: #fff;
  border-radius: 10px;
}
h2 {
  text-align: center;
  margin-bottom: 24px;
}
.code-row {
  display: flex;
  gap: 10px;
  width: 100%;
}
.code-row .el-input {
  flex: 1;
}
.btn-register {
  width: 100%;
}
.login-link {
  text-align: center;
  font-size: 13px;
  color: #606266;
}
.login-link a {
  color: #409eff;
  text-decoration: none;
}
.icp {
  margin-top: 12px;
  text-align: center;
  font-size: 12px;
  color: #c0c4cc;
}
</style>
