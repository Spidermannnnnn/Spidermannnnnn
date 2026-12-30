<template>
  <view class="player-page">
    <video
      v-if="playUrl"
      :src="playUrl"
      class="video"
      :controls="unlocked"
      autoplay
      @timeupdate="onTime"
      @error="onVideoError"
    ></video>
    <view v-else class="video loading">
      <text>{{ loadingText }}</text>
    </view>

    <!-- 未解锁遮罩 -->
    <view v-if="playUrl && !unlocked" class="pay-mask">
      <text class="pay-title">试看已结束</text>
      <text class="pay-sub">解锁后可观看全集</text>
      <button class="pay-btn" :disabled="buying" @click="buy">
        {{ buying ? '处理中...' : '解锁全集 ¥' + (drama.price || 0) }}
      </button>
    </view>

    <!-- 合规标识：AI 生成内容需向观众明示 -->
    <view v-if="aiLabel" class="ai-badge">
      <text class="ai-dot">AI</text>
      <text class="ai-text">{{ aiLabel }}</text>
    </view>

    <!-- 剧集信息 -->
    <view v-if="drama.title" class="meta">
      <text class="title">{{ drama.title }}</text>
      <text class="desc">{{ drama.description || drama.desc || '' }}</text>
      <text v-if="drama.filing_no" class="filing">备案号：{{ drama.filing_no }}</text>
    </view>
  </view>
</template>

<script>
import api from '@/api/index.js'

export default {
  data() {
    return {
      drama: {},
      dramaId: 0,
      unlocked: false,
      playUrl: '',
      // 播放地址来源：cdn / presigned / external / local / fallback
      playMode: '',
      // true 表示这次播放地址直接来自本地缓存，没有请求服务端
      fromCache: false,
      loadingText: '正在加载...',
      buying: false
    }
  },
  computed: {
    // AI 标识文案：详情接口返回 ai_generated + ai_label_text，兜底用默认文案
    aiLabel() {
      if (this.drama.ai_generated === false) return ''
      return this.drama.ai_label_text || (this.drama.ai_generated ? '本剧由AI生成' : '')
    }
  },
  onLoad(opt) {
    if (!opt || !opt.id) {
      this.loadingText = '缺少剧目参数'
      return
    }
    this.dramaId = Number(opt.id)
    this.loadDrama(opt.id)
  },
  methods: {
    async loadDrama(id) {
      try {
        // 详情是公开接口（可被 CDN 边缘缓存），不再包含 owned 与成片地址
        const detail = await api.contentApi.dramaDetail(id)
        this.drama = detail || {}

        // 解锁状态优先用本地缓存的全量包（启动时取一次），避免每进一集打一次接口
        this.unlocked = await this.loadUnlocked(id)

        // 播放地址只认服务端签发结果（CDN 或对象存储预签名直链），
        // 视频字节流因此完全不经过应用反代。
        const playable = await this.resolvePlayUrl()
        if (!playable) {
          this.loadingText = '该剧目暂无可用视频源'
          return
        }
        const previewSec = Number(this.drama.free_preview_sec || 0)
        this.playUrl = this.unlocked || previewSec <= 0 ? playable : playable + '#t=0,' + previewSec
      } catch (err) {
        const status = err && err.statusCode
        this.loadingText = status === 404 ? '剧目不存在或已下架' : '加载剧集失败，请稍后重试'
        console.error('加载剧集失败', err)
      }
    },
    // 解锁判断：本地 entitlements（5 分钟）→ 远端全量包 → 单集 state 兜底
    async loadUnlocked(id) {
      const cache = this.readEntitlements()
      if (cache && Array.isArray(cache.owned_drama_ids)) {
        return cache.owned_drama_ids.map(Number).indexOf(Number(id)) > -1
      }
      const ent = await this.fetchEntitlements()
      if (ent && Array.isArray(ent.owned_drama_ids)) {
        return ent.owned_drama_ids.map(Number).indexOf(Number(id)) > -1
      }
      // 全量包取不到（未登录/接口异常）时，退到单集接口，再退到已购列表
      try {
        const st = await api.contentApi.dramaState(id)
        if (st && st.owned === true) return true
      } catch (e) { /* 未登录 */ }
      try {
        const owned = await api.contentApi.payOwned()
        const list = Array.isArray(owned) ? owned : (owned && owned.list) || []
        return list.map(Number).indexOf(Number(id)) > -1
      } catch (e) {
        return false
      }
    },
    readEntitlements() {
      try {
        const c = uni.getStorageSync('dh_entitlements')
        if (!c || !c.ts) return null
        if (Date.now() - Number(c.ts) > 300 * 1000) return null
        return c.data || null
      } catch (e) {
        return null
      }
    },
    async fetchEntitlements() {
      try {
        const data = await api.contentApi.payEntitlements()
        if (data && Array.isArray(data.owned_drama_ids)) {
          uni.setStorageSync('dh_entitlements', { ts: Date.now(), data: data })
          return data
        }
      } catch (e) {
        // 未登录：正常情况，不报错
      }
      return null
    },
    // 本地播放地址缓存：签名有效期通常 4 小时，期间重复进同一部剧不必再签发。
    // 提前 60 秒过期，避免临界时刻拿到已失效的地址。
    readPlayUrl(id) {
      try {
        const c = uni.getStorageSync('dh_play_url_' + id)
        if (!c || !c.url) return null
        if (Number(c.expires_at || 0) - Date.now() < 60000) return null
        this.playMode = c.mode || ''
        this.fromCache = true
        return c.url
      } catch (e) {
        return null
      }
    },
    writePlayUrl(id, res) {
      try {
        const ttl = Number(res.expires_in || 0) || 300
        uni.setStorageSync('dh_play_url_' + id, {
          url: res.url,
          mode: res.mode || '',
          expires_at: Date.now() + Math.max(60, ttl - 60) * 1000
        })
      } catch (e) { /* 存储失败不影响播放 */ }
    },
    clearPlayUrlCache(id) {
      try {
        uni.removeStorageSync('dh_play_url_' + (id || this.dramaId || this.drama.id))
      } catch (e) { /* ignore */ }
    },
    // 取可播放地址（CDN 或对象存储预签名直链）。失败返回空，
    // 由调用方提示「暂无可用视频源」——详情接口已公开化，不再存放片地址可回退。
    async resolvePlayUrl() {
      const id = this.dramaId || this.drama.id
      const cached = this.readPlayUrl(id)
      if (cached) {
        return cached
      }
      this.fromCache = false
      try {
        const res = await api.contentApi.dramaPlayUrl(id)
        if (res && res.url) {
          this.playMode = res.mode || ''
          this.writePlayUrl(id, res)
          return res.url
        }
      } catch (e) {
        console.warn('play-url 获取失败', e)
      }
      return ''
    },
    onTime(e) {
      // 试看结束自动停，避免盗播
      const previewSec = Number(this.drama.free_preview_sec || 0)
      if (!this.unlocked && previewSec > 0 && e.detail.currentTime >= previewSec) {
        uni.showToast({ title: '试看结束', icon: 'none' })
      }
    },
    onVideoError() {
      this.loadingText = '视频加载失败，请检查视频地址或 CDN'
    },
    async buy() {
      if (this.buying) return
      this.buying = true
      try {
        const res = await api.contentApi.payCreate(this.drama.id)
        if (res && res.paid) {
          uni.showToast({ title: res.already_owned ? '已解锁，无需重复购买' : '解锁成功', icon: 'none' })
          this.unlocked = true
          // 解锁后必须重签：之前非会员拿到的可能是试看策略下的地址，
          // 而且本地还有一份旧缓存，要一起清掉
          this.clearPlayUrlCache(this.dramaId || this.drama.id)
          try { uni.removeStorageSync('dh_entitlements') } catch (e) { /* ignore */ }
          const playable = await this.resolvePlayUrl()
          if (playable) {
            this.playUrl = playable
          } else {
            uni.showToast({ title: '解锁成功，但播放地址获取失败，请重进', icon: 'none' })
          }
        } else {
          uni.showToast({ title: '解锁未完成，请重试', icon: 'none' })
        }
      } catch (err) {
        // 后端 400 会带 detail（如「余额不足，需 ¥9.90，当前 ¥0.00」）
        const detail = (err && err.data && (err.data.detail || err.data.msg)) || ''
        const status = err && err.statusCode
        if (detail && detail.indexOf('余额不足') >= 0) {
          uni.showModal({
            title: '余额不足',
            content: detail + '\n\n先去充值再回来解锁？',
            confirmText: '去充值',
            cancelText: '再想想',
            success: (r) => {
              if (r.confirm) {
                // wallet 是 tabBar 页面，必须用 switchTab
                uni.switchTab({ url: '/pages/wallet/wallet' })
              }
            }
          })
        } else if (detail) {
          uni.showModal({ title: '解锁失败', content: detail, showCancel: false })
        } else if (status === 404) {
          uni.showToast({ title: '支付接口尚未开放', icon: 'none' })
        } else {
          uni.showToast({ title: '解锁失败，请稍后重试', icon: 'none' })
        }
      } finally {
        this.buying = false
      }
    }
  }
}
</script>

<style>
.player-page {
  position: relative;
  width: 100%;
  height: 100vh;
  background: #000000;
}
.video {
  width: 100%;
  height: 100%;
}
.video.loading {
  display: flex;
  align-items: center;
  justify-content: center;
  color: #a7a8af;
  font-size: 26rpx;
  text-align: center;
  padding: 0 48rpx;
}
.pay-mask {
  position: absolute;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  align-items: center;
  flex-direction: column;
  padding: 40rpx 48rpx 60rpx;
  background: linear-gradient(to top, rgba(0, 0, 0, 0.95), rgba(0, 0, 0, 0));
}
.pay-title {
  color: #ffffff;
  font-size: 30rpx;
  font-weight: 600;
}
.pay-sub {
  margin-top: 12rpx;
  color: #a7a8af;
  font-size: 24rpx;
}
.pay-btn {
  display: flex;
  width: 80%;
  height: 84rpx;
  align-items: center;
  justify-content: center;
  margin-top: 32rpx;
  border-radius: 42rpx;
  background: #ff5b5b;
  color: #ffffff;
  font-size: 29rpx;
}
.pay-btn[disabled] {
  background: #7a3a3a;
}
.ai-badge {
  position: absolute;
  top: 24rpx;
  left: 24rpx;
  display: flex;
  align-items: center;
  padding: 8rpx 16rpx;
  border-radius: 8rpx;
  background: rgba(0, 0, 0, 0.55);
  border: 1rpx solid rgba(255, 255, 255, 0.25);
}
.ai-dot {
  font-size: 20rpx;
  font-weight: 700;
  color: #111111;
  background: #ffffff;
  border-radius: 4rpx;
  padding: 2rpx 8rpx;
  margin-right: 10rpx;
}
.ai-text {
  font-size: 22rpx;
  color: #ffffff;
}
.meta {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  display: flex;
  flex-direction: column;
  padding: 88rpx 32rpx 24rpx;
  background: linear-gradient(to bottom, rgba(0, 0, 0, 0.75), rgba(0, 0, 0, 0));
}
.meta .title {
  color: #ffffff;
  font-size: 34rpx;
  font-weight: 600;
}
.meta .desc {
  margin-top: 10rpx;
  color: #c9cad1;
  font-size: 24rpx;
  line-height: 1.5;
}
.meta .filing {
  margin-top: 10rpx;
  color: #8e8f99;
  font-size: 20rpx;
}
</style>
