<template>
  <view class="page">
    <view class="heading">
      <text class="title">我的已购</text>
      <text class="subtitle">已解锁 {{ items.length }} 部短剧</text>
    </view>

    <view v-if="loading" class="state">正在加载...</view>
    <view v-else-if="error" class="state">
      <text>{{ error }}</text>
      <button class="retry" size="mini" @click="load">重试</button>
    </view>
    <view v-else-if="items.length === 0" class="state">
      <text>还没有解锁过短剧</text>
      <button class="retry" size="mini" @click="goDramas">去逛逛</button>
    </view>

    <view v-for="item in items" :key="item.drama_id" class="item" @click="open(item)">
      <image v-if="item.cover" class="cover" :src="item.cover" mode="aspectFill" />
      <view v-else class="cover placeholder">短剧</view>
      <view class="info">
        <text class="name">{{ item.title }}</text>
        <text class="meta">{{ item.amount > 0 ? '实付 ¥' + item.amount.toFixed(2) : '免费解锁' }}</text>
        <text class="time">{{ formatTime(item.created_at) }}</text>
      </view>
      <text class="play">播放 ›</text>
    </view>
  </view>
</template>

<script>
import api from '@/api/index.js'

export default {
  data() {
    return {
      items: [],
      loading: false,
      error: ''
    }
  },
  onLoad() {
    this.load()
  },
  onPullDownRefresh() {
    this.load().finally(() => uni.stopPullDownRefresh())
  },
  methods: {
    async load() {
      if (this.loading) return
      this.loading = true
      this.error = ''
      try {
        const res = await api.contentApi.purchases()
        this.items = Array.isArray(res) ? res : (res && res.list) || []
      } catch (err) {
        const status = err && err.statusCode
        this.error = status === 401 ? '登录已失效，请重新登录' : '加载失败，请稍后重试'
      } finally {
        this.loading = false
      }
    },
    formatTime(t) {
      if (!t) return ''
      // 后端返回 ISO 字符串，如 2026-11-23T13:25:39
      return String(t).replace('T', ' ').slice(0, 16)
    },
    open(item) {
      uni.navigateTo({ url: '/pages/player/player?id=' + item.drama_id })
    },
    goDramas() {
      uni.switchTab({ url: '/pages/drama-list/drama-list' })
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
.state {
  display: flex;
  min-height: 300rpx;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 20rpx;
  color: #a7a8af;
  font-size: 26rpx;
}
.retry {
  margin: 0;
  padding: 0 28rpx;
  border-radius: 12rpx;
  background: #2a2b33;
  color: #ffffff;
  font-size: 24rpx;
  line-height: 56rpx;
}
.item {
  display: flex;
  align-items: center;
  margin-bottom: 20rpx;
  padding: 18rpx;
  border-radius: 20rpx;
  background: #1b1c21;
}
.cover {
  width: 140rpx;
  height: 186rpx;
  flex: none;
  border-radius: 14rpx;
  background: #292a31;
}
.placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #a7a8af;
  font-size: 24rpx;
}
.info {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  padding: 0 18rpx;
}
.name {
  overflow: hidden;
  font-size: 30rpx;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.meta {
  margin-top: 12rpx;
  color: #ff8a8a;
  font-size: 24rpx;
}
.time {
  margin-top: 8rpx;
  color: #6b6d77;
  font-size: 22rpx;
}
.play {
  color: #a9a2f0;
  font-size: 26rpx;
}
</style>
