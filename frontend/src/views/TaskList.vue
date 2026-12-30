<template>
  <div class="task-page">
    <h2>渲染任务历史</h2>
    <table class="task-table">
      <thead>
        <tr>
          <th>Task ID</th>
          <th>状态</th>
          <th>进度</th>
          <th>视频</th>
          <th>创建时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in list" :key="item.id">
          <td>{{ item.task_id }}</td>
          <td :class="item.status === 'done' ? 'ok' : 'run'">{{ item.status }}</td>
          <td>{{ item.progress }}%</td>
          <td>
            <a v-if="item.video_url" :href="item.video_url" target="_blank">预览</a>
            <span v-else>-</span>
          </td>
          <td>{{ item.created_at }}</td>
          <td>
            <button @click="loadCanvas(item.nodes, item.edges)">载入画布</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import axios from '@/api/request'
import { useRouter } from 'vue-router'
const router = useRouter()
const list = ref([])

const fetchList = async () => {
  const res = await axios.get('/task/record/list')
  list.value = res.data.data
}
const loadCanvas = (nodes, edges) => {
  router.push({
    path:'/canvas',
    query:{
      nodes:JSON.stringify(nodes),
      edges:JSON.stringify(edges)
    }
  })
}
onMounted(fetchList)
</script>
<style scoped>
.task-page{padding:24px;color:#fff;background:#111419;height:100vh;box-sizing:border-box;}
.task-table{width:100%;border-collapse:collapse;margin-top:16px;}
.task-table th,.task-table td{border:1px solid #333;padding:10px;text-align:left;}
.ok{color:#4ade80}
.run{color:#facc15}
button{padding:4px 8px;background:#2563eb;color:#fff;border:none;border-radius:4px;cursor:pointer;}
a{color:#60a5fa}
</style>
