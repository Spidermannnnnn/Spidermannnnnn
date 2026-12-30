<template>
  <view class="page">
    <view class="heading">
      <text class="title">精选短剧</text>
      <text class="subtitle">发现下一部想追的故事</text>
    </view>

    <!-- 首屏加载 -->
    <view v-if="loading && dramas.length === 0" class="state">正在加载...</view>

    <!-- 加载失败：区分接口未开放（404）与网络错误 -->
    <view v-else-if="error && dramas.length === 0" class="state">
      <text>{{ error }}</text>
      <button class="retry" size="mini" @click="loadPage(true)">重新加载</button>
    </view>

    <view v-else-if="dramas.length === 0" class="state">暂时还没有可观看的短剧</view>

    <view v-for="drama in dramas" :key="drama.id" class="drama-card" @click="openDrama(drama)">
      <view class="cover-wrap">
        <image v-if="drama.cover" class="cover" :src="drama.cover" mode="aspectFill" />
        <view v-else class="cover cover-placeholder">短剧</view>
        <text v-if="drama.ai_generated !== false" class="ai-tag">AI</text>
      </view>
      <view class="info">
        <text class="drama-title">{{ drama.title }}</text>
        <text class="description">{{ drama.desc || drama.description || '精彩内容，即刻开场' }}</text>
        <text v-if="drama.price != null" class="price">¥{{ drama.price }}</text>
      </view>
      <text class="arrow">›</text>
    </view>

    <!-- 分页状态 -->
    <view v-if="dramas.length > 0" class="load-more">
      <text v-if="loadingMore">加载中...</text>
      <text v-else-if="finished">— 已经到底了 —</text>
      <text v-else @click="loadPage(false)">上拉加载更多</text>
    </view>
  </view>
</template>

<script>
import api from '@/api/index.js'

export default {
  data() {
    return {
      dramas: [],
      page: 1,
      size: 10,
      total: 0,
      loading: false,
      loadingMore: false,
      finished: false,
      error: ''
    }
  },
  onLoad() {
    this.loadPage(true)
  },
  onPullDownRefresh() {
    this.loadPage(true).finally(() => uni.stopPullDownRefresh())
  },
  onReachBottom() {
    this.loadPage(false)
  },
  methods: {
    /**
     * @param {Boolean} reset true=重置到第一页（首屏/下拉刷新），false=加载下一页
     */
    async loadPage(reset) {
      if (reset) {
        if (this.loading) return
        this.page = 1
        this.finished = false
        this.error = ''
        this.loading = true
      } else {
        if (this.loading || this.loadingMore || this.finished) return
        this.loadingMore = true
      }

      try {
        const res = await api.contentApi.dramaList({
          status: 'published',
          page: this.page,
          size: this.size
        })

        const list = Array.isArray(res) ? res : res.list || res.items || res.data || []
        const total = Array.isArray(res) ? list.length : Number(res.total || 0)

        if (reset) {
          this.dramas = list
        } else {
          this.dramas = this.dramas.concat(list)
        }

        this.total = total
        // 结束条件：返回条数不足一页，或累计条数已达到 total
        if (list.length < this.size || (total > 0 && this.dramas.length >= total)) {
          this.finished = true
        } else {
          this.page += 1
        }
      } catch (err) {
        const status = err && err.statusCode
        if (status === 404) {
          this.error = '剧目接口尚未开放（后端缺少 /api/v1/drama/list）'
        } else if (status === 401) {
          this.error = '登录已失效，请重新登录'
        } else {
          this.error = '短剧加载失败，请检查网络后重试'
        }
        console.error('加载短剧列表失败', err)
      } finally {
        this.loading = false
        this.loadingMore = false
      }
    },
    openDrama(drama) {
      uni.navigateTo({ url: '/pages/player/player?id=' + drama.id })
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
  min-height: 260rpx;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 20rpx;
  color: #a7a8af;
  font-size: 26rpx;
  text-align: center;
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
.drama-card {
  display: flex;
  align-items: center;
  margin-bottom: 20rpx;
  padding: 18rpx;
  border-radius: 20rpx;
  background: #1b1c21;
}
.cover-wrap {
  position: relative;
  width: 168rpx;
  height: 220rpx;
  flex: none;
}
.cover {
  width: 168rpx;
  height: 220rpx;
  flex: none;
  border-radius: 14rpx;
  background: #292a31;
}
.ai-tag {
  position: absolute;
  left: 10rpx;
  bottom: 10rpx;
  padding: 2rpx 10rpx;
  border-radius: 6rpx;
  background: rgba(255, 255, 255, 0.9);
  color: #1b1c21;
  font-size: 20rpx;
  font-weight: 700;
}
.cover-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #a7a8af;
}
.info {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  padding: 0 18rpx;
}
.drama-title {
  overflow: hidden;
  font-size: 30rpx;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.description {
  display: -webkit-box;
  overflow: hidden;
  margin-top: 14rpx;
  color: #a7a8af;
  font-size: 24rpx;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.price {
  margin-top: 20rpx;
  color: #ff6a6a;
  font-size: 27rpx;
}
.arrow {
  color: #777983;
  font-size: 42rpx;
}
.load-more {
  padding: 28rpx 0;
  color: #6b6d77;
  font-size: 24rpx;
  text-align: center;
}
</style>
