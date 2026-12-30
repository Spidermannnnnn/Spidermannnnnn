<template>
  <view class="page">
    <view class="heading">
      <text class="title">兑换码充值</text>
      <text class="subtitle">输入兑换码，额度实时到账</text>
    </view>

    <view class="form">
      <input
        v-model="code"
        class="input"
        placeholder="请输入兑换码"
        placeholder-class="ph"
        maxlength="32"
        @input="onInput"
      />
      <button class="btn" :disabled="submitting || !code.trim()" @click="submit">
        {{ submitting ? '兑换中...' : '立即兑换' }}
      </button>
    </view>

    <view v-if="result" class="result">
      <text class="result-title">兑换成功</text>
      <view class="result-row">
        <text class="result-label">到账额度</text>
        <text class="result-value">+{{ result.add_render_minutes || 0 }} 分钟 / +{{ result.add_storage_gb || 0 }} GB</text>
      </view>
      <view class="result-links">
        <text class="link" @click="goWallet">查看钱包 ›</text>
      </view>
    </view>

    <view class="tips">
      <text>· 兑换码不区分大小写，已自动转大写</text>
      <text>· 每个兑换码仅可使用一次，过期作废</text>
    </view>
  </view>
</template>

<script>
import api from '@/api/index.js'

export default {
  data() {
    return {
      code: '',
      submitting: false,
      result: null
    }
  },
  methods: {
    onInput() {
      // 输入即转大写，和后端比较逻辑保持一致
      this.code = this.code.toUpperCase()
    },
    async submit() {
      const value = this.code.trim()
      if (!value || this.submitting) return
      this.submitting = true
      this.result = null
      try {
        const res = await api.redeemApi.use(value)
        this.result = res || {}
        uni.showToast({ title: '兑换成功', icon: 'success' })
        this.code = ''
      } catch (err) {
        // 后端已返回 404/400 的中文 detail，request.js 已弹 toast，这里只做日志
        console.error('兑换失败', err)
      } finally {
        this.submitting = false
      }
    },
    goWallet() {
      uni.navigateTo({ url: '/pages/wallet/wallet' })
    }
  }
}
</script>

<style>
page {
  min-height: 100%;
  background: #101114;
  color: #ffffff;
}
.page {
  padding: 40rpx 32rpx;
}
.heading {
  display: flex;
  flex-direction: column;
  margin-bottom: 48rpx;
}
.title {
  font-size: 42rpx;
  font-weight: 700;
}
.subtitle {
  margin-top: 12rpx;
  color: #9a9ba3;
  font-size: 25rpx;
}
.form {
  display: flex;
  flex-direction: column;
}
.input {
  height: 96rpx;
  padding: 0 28rpx;
  border-radius: 16rpx;
  background: #1b1c21;
  color: #ffffff;
  font-size: 32rpx;
  letter-spacing: 3rpx;
}
.ph {
  color: #5d5f69;
  letter-spacing: 0;
}
.btn {
  display: flex;
  height: 92rpx;
  align-items: center;
  justify-content: center;
  margin-top: 28rpx;
  border-radius: 16rpx;
  background: #6f58d9;
  color: #ffffff;
  font-size: 31rpx;
}
.btn[disabled] {
  background: #3a3350;
  color: #8f8ba6;
}
.result {
  margin-top: 40rpx;
  padding: 30rpx 26rpx;
  border-radius: 20rpx;
  background: #1b1c21;
  border: 1rpx solid #3d3654;
}
.result-title {
  color: #4cd964;
  font-size: 28rpx;
  font-weight: 600;
}
.result-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 22rpx;
}
.result-label {
  color: #a7a8af;
  font-size: 25rpx;
}
.result-value {
  color: #ffcf70;
  font-size: 27rpx;
  font-weight: 600;
}
.result-links {
  margin-top: 26rpx;
}
.link {
  color: #8f86ff;
  font-size: 25rpx;
}
.tips {
  display: flex;
  flex-direction: column;
  margin-top: 48rpx;
  color: #6b6d77;
  font-size: 23rpx;
  line-height: 40rpx;
}
</style>
