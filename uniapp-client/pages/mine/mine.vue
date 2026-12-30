<template>
  <view class="page">
    <view class="profile">
      <view class="avatar">{{ avatarText }}</view>
      <view class="identity">
        <view class="name-row">
          <text class="name">{{ username || '游客' }}</text>
          <text v-if="isSuperuser" class="badge">管理员</text>
        </view>
        <text class="hint">{{ token ? (userId ? '用户 ID：' + userId : '欢迎回来') : '登录后享受完整服务' }}</text>
      </view>
    </view>

    <!-- 钱包卡片 -->
    <view class="wallet-card" @click="openWallet">
      <view class="wallet-left">
        <text class="wallet-label">账户余额</text>
        <text class="wallet-value">¥{{ balance }}</text>
      </view>
      <text class="wallet-more">明细 ›</text>
    </view>

    <view class="menu">
      <view class="menu-item" @click="openPurchased">
        <text>我的已购</text>
        <text class="arrow">›</text>
      </view>
      <view class="menu-item" @click="openWallet">
        <text>我的钱包</text>
        <text class="arrow">›</text>
      </view>
      <view class="menu-item" @click="openRedeem">
        <text>兑换码充值</text>
        <text class="arrow">›</text>
      </view>
      <view class="menu-item" @click="openCps">
        <text>推广中心</text>
        <text class="arrow">›</text>
      </view>
      <view class="menu-item" @click="openDramas">
        <text>短剧首页</text>
        <text class="arrow">›</text>
      </view>
    </view>

    <button v-if="token" class="logout" @click="logout">退出登录</button>
    <button v-else class="logout primary" @click="login">前往登录</button>
  </view>
</template>

<script>
import api from '@/api/index.js'
import { clearLogin } from '@/utils/request.js'

export default {
  data() {
    return {
      username: '',
      token: '',
      balance: '0.00',
      userId: 0,
      isSuperuser: false
    }
  },
  computed: {
    avatarText() {
      return this.username ? this.username.slice(0, 1).toUpperCase() : '我'
    }
  },
  onShow() {
    this.token = uni.getStorageSync('token') || ''
    this.username = uni.getStorageSync('username') || ''
    this.userId = Number(uni.getStorageSync('user_id') || 0)
    if (this.token) {
      this.loadBalance()
      this.loadProfile()
    }
  },
  onPullDownRefresh() {
    Promise.all([this.loadBalance(), this.loadProfile()]).finally(() => uni.stopPullDownRefresh())
  },
  methods: {
    async loadProfile() {
      try {
        const me = await api.authApi.me()
        this.userId = Number(me.id || 0)
        this.isSuperuser = !!me.is_superuser
        if (me.username) {
          this.username = me.username
          uni.setStorageSync('username', me.username)
        }
        uni.setStorageSync('user_id', this.userId)
      } catch (e) {
        // 401 时 request.js 会自己清登录态并跳登录页
      }
    },
    async loadBalance() {
      try {
        const wallet = await api.walletApi.detail()
        this.balance = Number(wallet.balance || 0).toFixed(2)
      } catch (e) {
        this.balance = '0.00'
      }
    },
    requireLogin() {
      if (!this.token) {
        uni.showToast({ title: '请先登录', icon: 'none' })
        uni.navigateTo({ url: '/pages/login/login' })
        return false
      }
      return true
    },
    openWallet() {
      if (!this.requireLogin()) return
      uni.navigateTo({ url: '/pages/wallet/wallet' })
    },
    openPurchased() {
      if (!this.requireLogin()) return
      uni.navigateTo({ url: '/pages/purchased/purchased' })
    },
    openRedeem() {
      if (!this.requireLogin()) return
      uni.navigateTo({ url: '/pages/redeem/redeem' })
    },
    openCps() {
      if (!this.requireLogin()) return
      uni.navigateTo({ url: '/pages/cps/cps' })
    },
    openDramas() {
      // drama-list 已是 tabBar 页面，必须用 switchTab，navigateTo 会失败
      uni.switchTab({ url: '/pages/drama-list/drama-list' })
    },
    login() {
      uni.navigateTo({ url: '/pages/login/login' })
    },
    logout() {
      uni.showModal({
        title: '退出登录',
        content: '退出后需重新登录才能观看与充值，确认退出？',
        confirmText: '退出',
        cancelText: '取消',
        success: (r) => {
          if (!r.confirm) return
          clearLogin()
          uni.removeStorageSync('user_id')
          this.token = ''
          this.username = ''
          this.userId = 0
          this.isSuperuser = false
          this.balance = '0.00'
          uni.showToast({ title: '已退出登录', icon: 'success' })
          setTimeout(() => {
            uni.reLaunch({ url: '/pages/login/login' })
          }, 500)
        }
      })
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
  padding: 32rpx 28rpx 60rpx;
}
.profile {
  display: flex;
  align-items: center;
  margin: 18rpx 0 28rpx;
  padding: 28rpx;
  border-radius: 20rpx;
  background: #1b1c21;
}
.avatar {
  display: flex;
  width: 96rpx;
  height: 96rpx;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: #6f58d9;
  font-size: 38rpx;
  font-weight: 700;
}
.identity {
  display: flex;
  flex-direction: column;
  margin-left: 22rpx;
}
.name {
  font-size: 32rpx;
  font-weight: 600;
}
.name-row {
  display: flex;
  align-items: center;
}
.badge {
  margin-left: 14rpx;
  padding: 4rpx 14rpx;
  border-radius: 999rpx;
  background: rgba(111, 88, 217, 0.28);
  color: #b9aef5;
  font-size: 20rpx;
}
.hint {
  margin-top: 10rpx;
  color: #9a9ba3;
  font-size: 24rpx;
}
.wallet-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 28rpx;
  padding: 32rpx 28rpx;
  border-radius: 20rpx;
  background: linear-gradient(135deg, #6f58d9, #4a3a9e);
}
.wallet-left {
  display: flex;
  flex-direction: column;
}
.wallet-label {
  color: rgba(255, 255, 255, 0.75);
  font-size: 24rpx;
}
.wallet-value {
  margin-top: 12rpx;
  font-size: 46rpx;
  font-weight: 700;
}
.wallet-more {
  color: rgba(255, 255, 255, 0.8);
  font-size: 25rpx;
}
.menu {
  overflow: hidden;
  border-radius: 20rpx;
  background: #1b1c21;
}
.menu-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 28rpx;
  border-bottom: 1rpx solid #292a31;
  font-size: 28rpx;
}
.menu-item:last-child {
  border-bottom: 0;
}
.arrow {
  color: #777983;
  font-size: 40rpx;
}
.logout {
  margin-top: 34rpx;
  border-radius: 16rpx;
  background: #1b1c21;
  color: #ffffff;
  font-size: 29rpx;
}
.logout.primary {
  background: #6f58d9;
}
</style>
