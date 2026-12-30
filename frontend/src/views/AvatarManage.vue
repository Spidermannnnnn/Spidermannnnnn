<template>
  <div class="page">
    <el-upload action="/avatar/upload" :http-request="handleUpload" list-type="picture-card">
      <el-button>涓婁紶鏁板瓧浜哄舰璞?/el-button>
    </el-upload>
    <el-table :data="list" border class="mt-4">
      <el-table-column prop="name" label="褰㈣薄鍚嶇О"/>
      <el-table-column prop="url" label="璧勬簮鍦板潃"/>
    </el-table>
  </div>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import request from '@/utils/request'
const list = ref([])

const load = async ()=>{
  list.value = await request.get('/avatar/list')
}

const handleUpload = async (opt) => {
  const form = new FormData()
  form.append('file', opt.file)
  await request.post('/avatar/upload', form)
  load()
}
onMounted(load)
</script>

