<template>
  <div class="asset-page">
    <Sidebar />
    <div class="main">
      <Header title="素材库" />
      <div class="toolbar mt-4 flex gap-3">
        <el-select v-model="cate" placeholder="分类">
          <el-option label="视频" value="video"/>
          <el-option label="音频BGM" value="bgm"/>
          <el-option label="图片头像" value="avatar"/>
          <el-option label="ASR音频" value="asr"/>
        </el-select>
        <el-button type="primary" @click="openUpload">上传素材</el-button>
      </div>
      <div class="grid grid-cols-4 gap-4 mt-4">
        <div class="asset-card" v-for="item in assetList" :key="item.id">
          <div class="preview">
            <img v-if="item.type==='image'" :src="item.url"/>
            <video v-else-if="item.type==='video'" :src="item.url" controls></video>
            <audio v-else :src="item.url" controls>
          </div>
          <div class="name">{{item.name}}</div>
          <div class="ops">
            <button @click="previewAsset(item)">预览</button>
            <button @click="delAsset(item)">删除</button>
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
const cate = ref('')
const assetList = ref([])
const loadAsset = async ()=>{
  const res = await api.get('/asset/list',{params:{cate:cate.value}})
  assetList.value = res.data
}
const openUpload = ()=>{}
const previewAsset = ()=>{}
const delAsset = async (item)=>await api.delete(`/asset/${item.id}`)
onMounted(()=>loadAsset())
</script>
<style scoped>
.asset-card{background:#1e1e2e;padding:10px;border-radius:8px;color:#fff}
.preview{height:120px;background:#111;display:flex;align-items:center;justify-content:center}
.preview img,.preview video{max-height:100%;max-width:100%}
</style>

