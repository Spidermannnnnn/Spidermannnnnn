<template>
  <div class="canvas-page">
    <h2>画布管理</h2>
    <button class="back-btn" @click="$router.push('/canvas')">返回画布编辑器</button>
    <table class="canvas-table">
      <thead>
        <tr>
          <th>ID</th>
          <th>画布名称</th>
          <th>创建时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in list" :key="item.id">
          <td>{{ item.id }}</td>
          <td>{{ item.name }}</td>
          <td>{{ item.created_at }}</td>
          <td>
            <button @click="loadCanvas(item.nodes, item.edges)">载入编辑</button>
            <button class="del-btn" @click="delCanvas(item.id)">删除</button>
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
  const res = await axios.get('/canvas/list')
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
const delCanvas = async (cid) => {
  if(!confirm("确定删除该画布？")) return
  await axios.delete(`/canvas/${cid}`)
  fetchList()
}
onMounted(fetchList)
</script>
<style scoped>
.canvas-page{padding:24px;color:#fff;background:#111419;height:100vh;box-sizing:border-box;}
.back-btn{margin-bottom:16px;padding:6px 10px;background:#2563eb;color:#fff;border:none;border-radius:4px;cursor:pointer;}
.canvas-table{width:100%;border-collapse:collapse;margin-top:16px;}
.canvas-table th,.canvas-table td{border:1px solid #333;padding:10px;text-align:left;}
button{padding:4px 8px;background:#2563eb;color:#fff;border:none;border-radius:4px;cursor:pointer;margin:0 4px;}
.del-btn{background:#dc2626;}
</style>
