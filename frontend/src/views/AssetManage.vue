<template>
  <div class="page">
    <el-upload action="/asset/upload" :http-request="handleUpload" list-type="picture-card">
      <el-button>涓婁紶绱犳潗</el-button>
    </el-upload>
    <el-table :data="list" border class="mt-4">
      <el-table-column prop="name" label="绱犳潗鍚嶇О"/>
      <el-table-column prop="url" label="鍦板潃"/>
    </el-table>
  </div>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import request from '@/utils/request'
const list = ref([])

const load = async ()=>{
  list.value = await request.get('/asset/list')
}

const handleUpload = async (opt) => {
  const form = new FormData()
  form.append('file', opt.file)
  await request.post('/asset/upload', form)
  load()
}
onMounted(load)
</script>

