<template>
  <div class="live-page">
    <Sidebar />
    <div class="main">
      <Header title="直播中台" />
      <div class="grid grid-cols-3 gap-4 mt-4">
        <div class="card">
          <h3>直播列表</h3>
          <div class="live-item" v-for="item in liveList" :key="item.id">
            <div class="live-title">{{ item.title }}</div>
            <div class="live-status">
              <span :class="item.status"> {{ item.status }}</span>
            </div>
            <div class="live-ops">
              <button @click="startLive(item)">推流</button>
              <button @click="stopLive(item)">停止</button>
              <button @click="openEdit(item)">编辑</button>
            </div>
          </div>
          <button class="btn-primary mt-3" @click="addLive">新建直播</button>
        </div>
        <div class="card">
          <h3>RTMP 推流信息</h3>
          <div class="form-item">
            <label>推流地址</label>
            <input v-model="rtmpUrl" readonly />
          </div>
          <div class="form-item">
            <label>流 Key</label>
            <input v-model="streamKey" readonly />
          </div>
          <button @click="copyRtmp">复制</button>
        </div>
        <div class="card">
          <h3>实时弹幕</h3>
          <div class="danmaku-box">
            <div v-for="d in danmakuList" :key="d.id">[{{d.user}}] {{d.content}}</div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import Sidebar from '@/components/Sidebar.vue'
import Header from '@/components/Header.vue'
import api from '@/api'
const liveList = ref([])
const danmakuList = ref([])
const rtmpUrl = ref('rtmp://127.0.0.1:8554/live')
const streamKey = ref('drama-001')
const loadLive = async () => {
  const res = await api.get('/live/list')
  liveList.value = res.data
}
const loadDanmaku = async () => {
  const res = await api.get('/live/danmaku')
  danmakuList.value = res.data
}
const startLive = async (item) => await api.post(`/live/${item.id}/start`)
const stopLive = async (item) => await api.post(`/live/${item.id}/stop`)
const addLive = () => { /* open dialog */ }
const openEdit = () => {}
const copyRtmp = () => navigator.clipboard.writeText(rtmpUrl.value + '/' + streamKey.value)
onMounted(()=>{ loadLive(); loadDanmaku() })
</script>
<style scoped>
.card{background:#1e1e2e;padding:16px;border-radius:8px}
.live-item{padding:8px;border-bottom:1px solid #333}
.danmaku-box{height:240px;overflow-y:auto;background:#111;padding:8px}
.btn-primary{background:#2563eb;color:#fff;padding:6px 12px;border-radius:4px}
</style>

