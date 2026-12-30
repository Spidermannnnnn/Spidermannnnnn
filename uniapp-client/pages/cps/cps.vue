<template>
  <view class="page">
    <view class="heading">
      <text class="title">分享有礼</text>
      <text class="subtitle">邀请好友观看短剧，查看你的推广收益</text>
    </view>

    <view class="panel">
      <text class="label">我的推广位</text>
      <view class="code-row">
        <text class="code">{{ promoterId ? '#' + promoterId : '尚未开通' }}</text>
        <button class="mini-btn" :disabled="creating" @click="createPromoter">
          {{ creating ? '开通中...' : promoterId ? '刷新数据' : '开通推广位' }}
        </button>
      </view>
      <button v-if="inviteCode" class="copy-btn" @click="copyCode">复制邀请码</button>
    </view>

    <view class="stat-row">
      <view class="stat-item">
        <text class="stat-value">{{ totalCommission }}</text>
        <text class="stat-label">累计佣金（元）</text>
      </view>
      <view class="stat-item">
        <text class="stat-value">{{ orderCount }}</text>
        <text class="stat-label">成交单数</text>
      </view>
    </view>

    <view class="section-title">佣金记录</view>

    <view v-if="loading" class="state">正在加载...</view>
    <view v-else-if="error" class="state">
      <text>{{ error }}</text>
      <button class="mini-btn" @click="loadStat">重新加载</button>
    </view>
    <view v-else-if="!promoterId" class="state">开通推广位后即可查看佣金</view>
    <view v-else-if="totalCommission === '0.00' && orderCount === 0" class="state">还没有佣金记录</view>
  </view>
</template>

<script>
import api from '@/api/index.js'

export default {
  data() {
    return {
      promoterId: Number(uni.getStorageSync('cps_promoter_id') || 0),
      inviteCode: uni.getStorageSync('invite_code') || '',
      totalCommission: '0.00',
      orderCount: 0,
      loading: false,
      creating: false,
      error: ''
    }
  },
  onLoad() {
    if (this.promoterId) this.loadStat()
  },
  onPullDownRefresh() {
    this.loadStat().finally(() => uni.stopPullDownRefresh())
  },
  methods: {
    async createPromoter() {
      if (this.creating) return
      if (!uni.getStorageSync('token')) {
        uni.showToast({ title: '请先登录', icon: 'none' })
        return
      }
      this.creating = true
      try {
        const userId = Number(uni.getStorageSync('user_id') || 0)
        const res = await api.cpsApi.createPromoter({
          tenant_id: 0,
          user_id: userId,
          rate: 0.1
        })
        this.promoterId = Number(res.id || 0)
        uni.setStorageSync('cps_promoter_id', this.promoterId)

        // 顺手创建一条推广短链，拿到短链码展示
        try {
          const link = await api.cpsApi.createLink({ promoter_id: this.promoterId, target_script_id: null })
          this.inviteCode = link.link_code || ''
          uni.setStorageSync('invite_code', this.inviteCode)
        } catch (e) {
          console.error('创建推广短链失败', e)
        }
        uni.showToast({ title: '推广位已开通', icon: 'success' })
        this.loadStat()
      } catch (err) {
        if (err && err.statusCode === 404) {
          uni.showToast({ title: '推广接口未开放（后端 cps 路由未挂载）', icon: 'none' })
          this.error = '推广接口尚未开放'
        } else if (err && err.statusCode === 403) {
          uni.showToast({ title: '当前账号无推广权限', icon: 'none' })
        }
        console.error('开通推广位失败', err)
      } finally {
        this.creating = false
      }
    },
    async loadStat() {
      if (!this.promoterId) {
        this.error = ''
        return
      }
      this.loading = true
      this.error = ''
      try {
        const stat = await api.cpsApi.stat(this.promoterId)
        this.totalCommission = Number((stat && stat.total_commission) || 0).toFixed(2)
        this.orderCount = Number((stat && stat.order_count) || 0)
      } catch (err) {
        this.error = err && err.statusCode === 404 ? '佣金统计接口尚未开放' : '佣金数据加载失败，请稍后重试'
        console.error('加载佣金数据失败', err)
      } finally {
        this.loading = false
      }
    },
    copyCode() {
      uni.setClipboardData({
        data: this.inviteCode,
        success: () => uni.showToast({ title: '已复制', icon: 'success' })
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
.heading {
  display: flex;
  flex-direction: column;
  margin: 12rpx 0 32rpx;
}
.title {
  font-size: 42rpx;
  font-weight: 700;
}
.subtitle {
  margin-top: 10rpx;
  color: #9a9ba3;
  font-size: 25rpx;
}
.panel {
  padding: 26rpx;
  border-radius: 20rpx;
  background: #1b1c21;
}
.label {
  font-size: 29rpx;
  font-weight: 600;
}
.code-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 24rpx 0;
}
.code {
  color: #ffcf70;
  font-size: 34rpx;
  letter-spacing: 2rpx;
}
.mini-btn {
  margin: 0;
  padding: 0 26rpx;
  border-radius: 12rpx;
  background: #2a2b33;
  color: #ffffff;
  font-size: 24rpx;
  line-height: 58rpx;
}
.mini-btn[disabled] {
  opacity: 0.6;
}
.copy-btn {
  display: flex;
  height: 76rpx;
  align-items: center;
  justify-content: center;
  border-radius: 14rpx;
  background: #26272e;
  color: #c9cad1;
  font-size: 26rpx;
}
.stat-row {
  display: flex;
  margin-top: 24rpx;
}
.stat-item {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  padding: 30rpx 0;
  border-radius: 18rpx;
  background: #1b1c21;
}
.stat-item + .stat-item {
  margin-left: 20rpx;
}
.stat-value {
  color: #ffcf70;
  font-size: 38rpx;
  font-weight: 700;
}
.stat-label {
  margin-top: 10rpx;
  color: #9a9ba3;
  font-size: 23rpx;
}
.section-title {
  margin: 42rpx 0 18rpx;
  font-size: 29rpx;
  font-weight: 600;
}
.state {
  display: flex;
  min-height: 200rpx;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 20rpx;
  color: #a7a8af;
  font-size: 25rpx;
  text-align: center;
}
</style>
