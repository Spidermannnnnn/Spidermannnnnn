﻿﻿﻿﻿﻿﻿<template>
  <div class="login-wrap">
    <div class="login-card">
      <h2>AI短剧SaaS后台</h2>
      <el-form ref="loginFormRef" :model="form" label-width="80px">
        <el-form-item label="账号" prop="username">
          <el-input v-model="form.username" />
        </el-form-item>
        <el-form-item label="密码" prop="password">
          <el-input v-model="form.password" type="password" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="handleLogin">登录</el-button>
          <router-link class="to-register" to="/register">注册新账号</router-link>
        </el-form-item>
      </el-form>
      <p class="agree-tip">
        登录即表示你已阅读并同意
        <router-link to="/terms">《用户协议》</router-link>
        与
        <router-link to="/privacy">《隐私政策》</router-link>
      </p>
      <div class="login-links">
        <router-link to="/terms">用户协议</router-link>
        <router-link to="/privacy">隐私政策</router-link>
        <router-link to="/minor">未成年人保护</router-link>
        <router-link to="/report">举报与投诉</router-link>
      </div>
      <p class="icp">ICP备案号：待填写</p>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage } from "element-plus";
import { useUserStore } from "@/stores/user";

const router = useRouter();
const userStore = useUserStore();
const form = ref({ username: "", password: "" });

const handleLogin = async () => {
  if (!form.value.username || !form.value.password) {
    ElMessage.warning("请输入账号和密码");
    return;
  }
  try {
    await userStore.login(form.value);
    ElMessage.success("登录成功");
    router.push("/dashboard");
  } catch (e: any) {
    console.error("[login 炸了]", e?.response?.status, e?.response?.config?.url, e?.response?.data);
    ElMessage.error(`登录失败 ${e?.response?.status ?? ""} → ${e?.response?.config?.url ?? "?"}  ${JSON.stringify(e?.response?.data ?? e?.message ?? "").slice(0,120)}`);
  }
};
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
  width: 360px;
  padding: 32px;
  background: #fff;
  border-radius: 10px;
}
h2 {
  text-align: center;
  margin-bottom: 24px;
}
.agree-tip {
  font-size: 12px;
  color: #909399;
  line-height: 1.6;
  margin: 4px 0 12px;
}
.agree-tip a {
  color: #409eff;
  text-decoration: none;
}
.login-links {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  font-size: 12px;
}
.login-links a {
  color: #606266;
  text-decoration: none;
}
.to-register {
  margin-left: 16px;
  color: #409eff;
  text-decoration: none;
}
.icp {
  margin-top: 12px;
  font-size: 12px;
  color: #c0c4cc;
}
</style>

