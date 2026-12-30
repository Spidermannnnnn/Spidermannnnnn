<template>
  <div style="padding:24px">
    <div class="toolbar">
      <h2>BGM背景音乐库</h2>
      <el-input v-model="keyword" placeholder="搜索名称/标签" style="width:240px" @input="loadList"/>
      <el-upload action="" :http-request="uploadBgm" :show-file-list="false">
        <el-button type="primary">上传音频</el-button>
      </el-upload>
    </div>

    <el-table :data="bgmList" border>
      <el-table-column prop="name" label="名称" />
      <el-table-column label="预览">
        <template #default="scope">
          <audio controls :src="scope.row.url" class="audio-player"/>
        </template>
      </el-table-column>
      <el-table-column prop="duration" label="时长(s)" />
      <el-table-column prop="volume" label="默认音量" />
      <el-table-column prop="tags" label="标签" />
      <el-table-column prop="remark" label="备注" />
      <el-table-column label="操作">
        <template #default="scope">
          <el-button danger link @click="del(scope.row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup>
import {ref, onMounted} from 'vue'
import axios from '@/api/request'
import { ElMessage } from 'element-plus'

const bgmList = ref([])
const keyword = ref("")

const loadList = async () => {
  const res = await axios.get("/bgm/list", {params:{keyword}})
  bgmList.value = res.data
}

const uploadBgm = async (opt) => {
  const form = new FormData()
  form.append("file", opt.file)
  await axios.post("/bgm/upload", form, {headers:{"Content-Type":"multipart/form-data"}})
  ElMessage.success("上传成功")
  loadList()
}

const del = async (id) => {
  await axios.delete(`/bgm/${id}`)
  ElMessage.success("已删除")
  loadList()
}

onMounted(()=> loadList())
</script>

<style scoped>
.toolbar{
  display:flex;
  gap:12px;
  align-items:center;
  margin-bottom:16px;
}
.audio-player{
  width:220px;
}
</style>

