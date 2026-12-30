<template>
  <view class="wrap">
    <view class="brand">
      <text class="brand-name">AI 短剧</text>
      <text class="brand-sub">登录后观看、充值、查收益</text>
    </view>

    <view class="form">
      <view class="field">
        <text class="label">账号</text>
        <input
          v-model="username"
          class="input"
          placeholder="请输入账号"
          placeholder-class="ph"
          confirm-type="next"
        />
      </view>
      <view class="field">
        <text class="label">密码</text>
        <input
          v-model="password"
          class="input"
          password
          placeholder="请输入密码"
          placeholder-class="ph"
          confirm-type="done"
          @confirm="login"
        />
      </view>

      <button class="btn" :disabled="loading || !canSubmit" @click="login">
        {{ loading ? "登录中..." : "登录" }}
      </button>

      <view class="tips">
        <text class="link" @click="goRegister">还没有账号？立即注册</text>
      </view>
      <view class="tips dim">
        <text>测试账号：viewer / Viewer@2026</text>
      </view>
    </view>
  </view>
</template>

<script>
import api from '@/api/index.js'
import { setLogin } from '@/utils/request.js'

export default {
  data() {
    return {
      username: '',
      password: '',
      loading: false
    }
  },
  computed: {
    canSubmit() {
      return this.username.trim() && this.password.trim()
    }
  },
  methods: {
    goRegister() {
      uni.navigateTo({ url: '/pages/register/register' })
    },
    async login() {
      if (!this.canSubmit || this.loading) return
      this.loading = true
      try {
        const res = await api.authApi.login(this.username.trim(), this.password.trim())
        const token = res.access_token
        if (!token) {
          uni.showToast({ title: '登录返回缺少 token', icon: 'none' })
          return
        }
        setLogin(token, this.username.trim())
        // 拉取用户信息，缓存 user_id 供充值下单使用
        try {
          const me = await api.authApi.me()
          uni.setStorageSync('user_id', me.id || 0)
        } catch (e) {
          uni.setStorageSync('user_id', 0)
        }
        uni.showToast({ title: '登录成功', icon: 'success' })
        setTimeout(() => {
          uni.reLaunch({ url: '/pages/drama-list/drama-list' })
        }, 500)
      } catch (e) {
        console.error('登录失败', e)
      } finally {
        this.loading = false
      }
    }
  }
}
</script>

<style>
page {
  background: #101114;
}
.wrap {
  padding: 100rpx 48rpx;
}
.brand {
  display: flex;
  flex-direction: column;
  margin-bottom: 80rpx;
}
.brand-name {
  font-size: 56rpx;
  font-weight: 700;
  letter-spacing: 4rpx;
  color: #ffffff;
}
.brand-sub {
  margin-top: 18rpx;
  color: #9a9ba3;
  font-size: 25rpx;
}
.form {
  display: flex;
  flex-direction: column;
}
.field {
  margin-bottom: 30rpx;
}
.label {
  display: block;
  margin-bottom: 12rpx;
  color: #a7a8af;
  font-size: 24rpx;
}
.input {
  height: 92rpx;
  padding: 0 28rpx;
  border-radius: 16rpx;
  background: #1b1c21;
  color: #ffffff;
  font-size: 29rpx;
}
.ph {
  color: #5d5f69;
}
.btn {
  display: flex;
  height: 92rpx;
  align-items: center;
  justify-content: center;
  margin-top: 30rpx;
  border-radius: 16rpx;
  background: #6f58d9;
  color: #ffffff;
  font-size: 31rpx;
}
.btn[disabled] {
  background: #3a3350;
  color: #8f8ba6;
}
.tips {
  margin-top: 32rpx;
  color: #6b6d77;
  font-size: 23rpx;
  text-align: center;
}
.tips.dim {
  margin-top: 12rpx;
  color: #4f515a;
}
.link {
  color: #8f83d6;
  font-size: 25rpx;
}
</style>
