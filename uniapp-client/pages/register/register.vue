<template>
  <view class="wrap">
    <view class="brand">
      <text class="brand-name">创建账号</text>
      <text class="brand-sub">注册后即可观看、充值、解锁短剧</text>
    </view>

    <view class="form">
      <view class="field">
        <text class="label">账号</text>
        <input
          v-model="username"
          class="input"
          placeholder="字母开头，3~20 位，可含数字下划线"
          placeholder-class="ph"
          maxlength="20"
          confirm-type="next"
        />
      </view>
      <view class="field">
        <text class="label">密码</text>
        <input
          v-model="password"
          class="input"
          password
          placeholder="至少 8 位，须含字母和数字"
          placeholder-class="ph"
          maxlength="64"
          confirm-type="next"
        />
      </view>
      <view class="field">
        <text class="label">确认密码</text>
        <input
          v-model="password2"
          class="input"
          password
          placeholder="再输一次密码"
          placeholder-class="ph"
          maxlength="64"
          confirm-type="done"
          @confirm="submit"
        />
      </view>

      <button class="btn" :disabled="loading || !canSubmit" @click="submit">
        {{ loading ? "注册中..." : "注册并登录" }}
      </button>

      <view class="tips">
        <text class="link" @click="goLogin">已有账号？去登录</text>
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
      password2: '',
      loading: false
    }
  },
  computed: {
    canSubmit() {
      return this.username.trim() && this.password.trim() && this.password2.trim()
    }
  },
  methods: {
    // 前端先做一遍同样的规则，避免为一个明显错误去跑一趟网络
    validate() {
      const u = this.username.trim()
      const p = this.password.trim()
      if (!/^[A-Za-z][A-Za-z0-9_]{2,19}$/.test(u)) {
        uni.showToast({ title: '账号需字母开头，3~20 位，只能字母/数字/下划线', icon: 'none' })
        return false
      }
      if (p.length < 8) {
        uni.showToast({ title: '密码至少 8 位', icon: 'none' })
        return false
      }
      if (!/[A-Za-z]/.test(p) || !/[0-9]/.test(p)) {
        uni.showToast({ title: '密码须同时包含字母和数字', icon: 'none' })
        return false
      }
      if (/\s/.test(p)) {
        uni.showToast({ title: '密码不能包含空格', icon: 'none' })
        return false
      }
      if (p !== this.password2.trim()) {
        uni.showToast({ title: '两次输入的密码不一致', icon: 'none' })
        return false
      }
      return true
    },
    async submit() {
      if (!this.canSubmit || this.loading) return
      if (!this.validate()) return
      this.loading = true
      try {
        const res = await api.authApi.register(this.username.trim(), this.password.trim())
        setLogin(res.access_token, res.username || this.username.trim())
        uni.setStorageSync('user_id', res.user_id || 0)
        uni.showToast({ title: '注册成功', icon: 'success' })
        setTimeout(() => {
          uni.reLaunch({ url: '/pages/drama-list/drama-list' })
        }, 500)
      } catch (e) {
        const detail = (e && e.data && e.data.detail) || ''
        let msg = '注册失败，请稍后重试'
        if (e && e.statusCode === 409) msg = '该用户名已被占用'
        else if (e && e.statusCode === 429) msg = '注册过于频繁，请稍后再试'
        else if (e && e.statusCode === 422) {
          // FastAPI 校验失败会把具体原因放在 detail 数组里
          msg = this.pickValidationMessage(e.data) || '账号或密码不符合要求'
        } else if (detail && typeof detail === 'string') {
          msg = detail
        }
        uni.showModal({ title: '注册失败', content: msg, showCancel: false })
      } finally {
        this.loading = false
      }
    },
    pickValidationMessage(body) {
      const d = body && body.detail
      if (Array.isArray(d) && d.length) {
        const first = d[0]
        return (first && first.msg ? first.msg : '').replace('Value error, ', '')
      }
      return ''
    },
    goLogin() {
      uni.navigateBack({
        fail: () => uni.reLaunch({ url: '/pages/login/login' })
      })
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
  margin-bottom: 70rpx;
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
  margin-bottom: 28rpx;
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
  margin-top: 26rpx;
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
  margin-top: 34rpx;
  text-align: center;
}
.link {
  color: #8f83d6;
  font-size: 25rpx;
}
</style>
