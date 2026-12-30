<template>
  <div class="dash-page">
    <Sidebar />
    <div class="main">
      <Header title="数据看板" />
      <div class="grid grid-cols-4 gap-4 mt-4">
        <div class="card">
          <div class="label">今日直播</div>
          <div class="num">{{ stat.liveToday }}</div>
        </div>
        <div class="card">
          <div class="label">脚本总数</div>
          <div class="num">{{ stat.scriptTotal }}</div>
        </div>
        <div class="card">
          <div class="label">任务成功</div>
          <div class="num">{{ stat.taskSuccess }}</div>
        </div>
        <div class="card">
          <div class="label">余额</div>
          <div class="num">{{ stat.balance }}</div>
        </div>
      </div>
      <div class="grid grid-cols-2 gap-4 mt-4">
        <div class="card">
          <h3>任务趋势</h3>
          <div class="chart-box"></div>
        </div>
        <div class="card">
          <h3>最近任务</h3>
          <div class="task-item" v-for="t in recentTask" :key="t.id">
            {{t.type}} - {{t.status}}
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
<script setup>
import {ref,onMounted} from 'vue'
import Sidebar from '@/components/Sidebar.vue'
import Header from '@/components/Header.vue'
import api from '@/api'
const stat = ref({liveToday:0,scriptTotal:0,taskSuccess:0,balance:0})
const recentTask = ref([])
const loadStat = async ()=>{
  const res = await api.get('/dashboard/stat')
  stat.value = res.data.stat
  recentTask.value = res.data.recent
}
onMounted(()=>loadStat())
</script>
<style scoped>
.card{background:#1e1e2e;padding:16px;border-radius:8px;color:#fff}
.num{font-size:28px;font-weight:bold;margin-top:6px}
.chart-box{height:220px;background:#111;margin-top:8px}
.task-item{padding:6px 0;border-bottom:1px solid #333}
</style>

