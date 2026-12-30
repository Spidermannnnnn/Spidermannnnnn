<template>
  <view class="page">
    <view class="balance-card">
      <text class="label">账户余额（元）</text>
      <text class="value">{{ balance }}</text>
      <view class="actions">
        <button class="action" @click="openRecharge">充值</button>
        <button class="action ghost" @click="openRedeem">兑换码</button>
      </view>
    </view>

    <view class="section-title">收支明细</view>

    <view v-if="loading && records.length === 0" class="state">正在加载...</view>
    <view v-else-if="error && records.length === 0" class="state">
      <text>{{ error }}</text>
      <button class="retry" size="mini" @click="loadPage(true)">重新加载</button>
    </view>
    <view v-else-if="records.length === 0" class="state">还没有收支记录</view>

    <view v-for="item in records" :key="item.id" class="record">
      <view class="record-left">
        <text class="record-title">{{ typeText(item.type) }}</text>
        <text class="record-time">{{ item.created_at || '' }}</text>
        <text v-if="item.remark" class="record-remark">{{ item.remark }}</text>
      </view>
      <view class="record-right">
        <text class="amount" :class="{ minus: Number(item.amount) < 0 }">
          {{ Number(item.amount) > 0 ? '+' : '' }}{{ item.amount }}
        </text>
        <text v-if="item.balance_after != null" class="after">余额 {{ item.balance_after }}</text>
      </view>
    </view>

    <view v-if="records.length > 0" class="load-more">
      <text v-if="loadingMore">加载中...</text>
      <text v-else-if="finished">— 已经到底了 —</text>
      <text v-else @click="loadPage(false)">上拉加载更多</text>
    </view>

    <!-- 充值弹层 -->
    <view v-if="showRecharge" class="sheet-mask" @click="showRecharge = false">
      <view class="sheet" @click.stop>
        <text class="sheet-title">充值金额</text>
        <input
          v-model="amount"
          class="sheet-input"
          type="digit"
          placeholder="请输入金额，如 100"
          placeholder-class="ph"
        />
        <view class="quick-row">
          <text v-for="v in quickAmounts" :key="v" class="quick" @click="amount = String(v)">¥{{ v }}</text>
        </view>
        <button class="sheet-btn" :disabled="submitting" @click="submitRecharge">
          {{ submitting ? '提交中...' : '创建充值订单' }}
        </button>
        <text class="sheet-tip">当前后端仅创建订单，支付网关回调后自动到账</text>
      </view>
    </view>
  </view>
</template>

<script>
import api from '@/api/index.js'

export default {
  data() {
    return {
      balance: '0.00',
      records: [],
      page: 1,
      size: 10,
      loading: false,
      loadingMore: false,
      finished: false,
      error: '',
      showRecharge: false,
      amount: '',
      quickAmounts: [10, 30, 50, 100, 300],
      submitting: false
    }
  },
  onLoad() {
    this.loadBalance()
    this.loadPage(true)
  },
  onPullDownRefresh() {
    Promise.all([this.loadBalance(), this.loadPage(true)]).finally(() => uni.stopPullDownRefresh())
  },
  onReachBottom() {
    this.loadPage(false)
  },
  methods: {
    typeText(type) {
      const map = {
        recharge: '充值到账',
        admin_adjust: '后台调整',
        consume: '消费扣款',
        refund: '退款',
        cps: '推广佣金',
        redeem: '兑换码充值'
      }
      return map[type] || type || '账户变动'
    },
    async loadBalance() {
      try {
        const wallet = await api.walletApi.detail()
        this.balance = Number(wallet.balance || 0).toFixed(2)
      } catch (e) {
        console.error('加载余额失败', e)
      }
    },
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
        const res = await api.walletApi.records(this.page, this.size)
        const list = (res && (res.list || res.items)) || []
        const total = Number((res && res.total) || 0)

        this.records = reset ? list : this.records.concat(list)
        if (list.length < this.size || (total > 0 && this.records.length >= total)) {
          this.finished = true
        } else {
          this.page += 1
        }
      } catch (err) {
        this.error = err && err.statusCode === 404 ? '流水接口尚未开放' : '收支明细加载失败'
        console.error('加载流水失败', err)
      } finally {
        this.loading = false
        this.loadingMore = false
      }
    },
    openRecharge() {
      this.showRecharge = true
    },
    openRedeem() {
      uni.navigateTo({ url: '/pages/redeem/redeem' })
    },
    async submitRecharge() {
      const value = Number(this.amount)
      if (!value || value <= 0) {
        uni.showToast({ title: '请输入正确的充值金额', icon: 'none' })
        return
      }
      this.submitting = true
      try {
        const userId = Number(uni.getStorageSync('user_id') || 0)
        const order = await api.rechargeApi.create({
          tenant_id: 0,
          user_id: userId,
          amount: value,
          pay_method: 'wxpay'
        })
        this.showRecharge = false
        this.amount = ''
        await this.handlePay(order)
      } catch (e) {
        // 503 = 支付通道未配置（后端 detail 会写明缺哪个环境变量）
        const detail = (e && e.data && e.data.detail) || ''
        uni.showModal({ title: '下单失败', content: detail || '请稍后重试', showCancel: false })
      } finally {
        this.submitting = false
      }
    },
    /** 按后端返回的 pay_params 分派到对应支付方式 */
    async handlePay(order) {
      const p = (order && order.pay_params) || {}
      const orderNo = order.order_no

      if (p.provider === 'mock') {
        const res = await new Promise((resolve) => {
          uni.showModal({
            title: '沙箱支付',
            content: '订单 ' + orderNo + '，金额 ¥' + Number(order.amount || 0).toFixed(2) + '\n点击「确认支付」模拟到账（仅开发环境）',
            confirmText: '确认支付',
            success: (r) => resolve(r.confirm),
            fail: () => resolve(false)
          })
        })
        if (!res) return
        try {
          const r = await api.rechargeApi.mockPay(orderNo)
          uni.showToast({ title: '支付成功，余额 ¥' + Number(r.balance || 0).toFixed(2), icon: 'none' })
          this.loadBalance()
          this.loadPage(true)
        } catch (err) {
          const detail = (err && err.data && err.data.detail) || '模拟支付失败'
          uni.showToast({ title: detail, icon: 'none' })
        }
        return
      }

      const payload = p.code_url || p.qr_code || ''
      if (!payload) {
        uni.showToast({ title: '未拿到支付二维码', icon: 'none' })
        return
      }
      // wxpay: weixin://...  alipay: https://qr.alipay.com/...
      uni.showModal({
        title: p.provider === 'wxpay' ? '微信支付' : '支付宝',
        content: '已生成支付码，复制后到对应 App 完成支付\n\n' + payload,
        confirmText: '复制支付码',
        success: (r) => {
          if (r.confirm) uni.setClipboardData({ data: payload })
        }
      })
      this.pollStatus(orderNo)
    },
    /** 轮询订单状态，最多 20 次 / 每次 3 秒 */
    async pollStatus(orderNo) {
      let tries = 0
      const timer = setInterval(async () => {
        tries += 1
        try {
          const st = await api.rechargeApi.status(orderNo)
          if (st && st.status === 'success') {
            clearInterval(timer)
            uni.showToast({ title: '充值到账', icon: 'none' })
            this.loadBalance()
            this.loadPage(true)
            return
          }
        } catch (e) {
          // 忽略单次轮询错误
        }
        if (tries >= 20) clearInterval(timer)
      }, 3000)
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
.balance-card {
  display: flex;
  flex-direction: column;
  padding: 36rpx 30rpx;
  border-radius: 20rpx;
  background: linear-gradient(135deg, #6f58d9, #4a3a9e);
}
.label {
  color: rgba(255, 255, 255, 0.78);
  font-size: 24rpx;
}
.value {
  margin-top: 14rpx;
  font-size: 58rpx;
  font-weight: 700;
}
.actions {
  display: flex;
  margin-top: 28rpx;
}
.action {
  margin: 0 20rpx 0 0;
  padding: 0 36rpx;
  border-radius: 40rpx;
  background: #ffffff;
  color: #4a3a9e;
  font-size: 26rpx;
  line-height: 68rpx;
}
.action.ghost {
  background: rgba(255, 255, 255, 0.16);
  color: #ffffff;
}
.section-title {
  margin: 40rpx 0 16rpx;
  font-size: 29rpx;
  font-weight: 600;
}
.state {
  display: flex;
  min-height: 200rpx;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 18rpx;
  color: #a7a8af;
  font-size: 25rpx;
  text-align: center;
}
.retry {
  margin: 0;
  padding: 0 26rpx;
  border-radius: 12rpx;
  background: #2a2b33;
  color: #ffffff;
  font-size: 24rpx;
  line-height: 54rpx;
}
.record {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  padding: 26rpx 4rpx;
  border-bottom: 1rpx solid #292a31;
}
.record-left {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
}
.record-title {
  font-size: 28rpx;
  font-weight: 600;
}
.record-time {
  margin-top: 10rpx;
  color: #858791;
  font-size: 23rpx;
}
.record-remark {
  margin-top: 8rpx;
  color: #6f717b;
  font-size: 22rpx;
}
.record-right {
  display: flex;
  align-items: flex-end;
  flex-direction: column;
  margin-left: 20rpx;
}
.amount {
  color: #4cd964;
  font-size: 30rpx;
  font-weight: 600;
}
.amount.minus {
  color: #ff7979;
}
.after {
  margin-top: 8rpx;
  color: #6f717b;
  font-size: 22rpx;
}
.load-more {
  padding: 28rpx 0;
  color: #6b6d77;
  font-size: 24rpx;
  text-align: center;
}
.sheet-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  display: flex;
  align-items: flex-end;
  background: rgba(0, 0, 0, 0.6);
}
.sheet {
  width: 100%;
  padding: 36rpx 32rpx 56rpx;
  border-radius: 24rpx 24rpx 0 0;
  background: #1b1c21;
}
.sheet-title {
  font-size: 30rpx;
  font-weight: 600;
}
.sheet-input {
  height: 88rpx;
  margin-top: 24rpx;
  padding: 0 26rpx;
  border-radius: 14rpx;
  background: #26272e;
  color: #ffffff;
  font-size: 30rpx;
}
.ph {
  color: #5d5f69;
}
.quick-row {
  display: flex;
  flex-wrap: wrap;
  margin-top: 20rpx;
}
.quick {
  margin: 0 16rpx 16rpx 0;
  padding: 12rpx 26rpx;
  border-radius: 30rpx;
  background: #26272e;
  color: #c9cad1;
  font-size: 25rpx;
}
.sheet-btn {
  display: flex;
  height: 88rpx;
  align-items: center;
  justify-content: center;
  margin-top: 12rpx;
  border-radius: 16rpx;
  background: #6f58d9;
  color: #ffffff;
  font-size: 30rpx;
}
.sheet-btn[disabled] {
  background: #3a3350;
}
.sheet-tip {
  display: block;
  margin-top: 20rpx;
  color: #6b6d77;
  font-size: 22rpx;
  text-align: center;
}
</style>
