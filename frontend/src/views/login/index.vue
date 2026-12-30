<template>
  <div class="login-wrap">
    <div class="login-card">
      <h2>AI短剧SaaS 登录</h2>
      <div class="form-item">
        <label>账号</label>
        <input v-model="form.username"/>
      </div>
      <div class="form-item">
        <label>密码</label>
        <input v-model="form.password" type="password"/>
      </div>
      <button class="btn-login" @click="doLogin">登录</button>
    </div>
  </div>
</template>
<script setup>
import {ref} from 'vue'
import {useRouter} from 'vue-router'
import api from '@/api'
const router = useRouter()
const form = ref({username:'',password:''})
const doLogin = async ()=>{
  const res = await api.post('/auth/login',form.value)
  localStorage.setItem('token',res.token)
  router.push('/dashboard')
}
</script>
<style scoped>
.login-wrap{display:flex;align-items:center;justify-content:center;height:100vh;background:#0f172a}
.login-card{width:360px;background:#1e293b;padding:24px;border-radius:10px;color:#fff}
.form-item{margin-bottom:14px}
.form-item input{width:100%;padding:8px;margin-top:4px}
.btn-login{width:100%;padding:10px;background:#2563eb;color:#fff;border:none;border-radius:6px;margin-top:10px}
</style>

