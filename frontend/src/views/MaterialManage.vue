<template>
<el-card>
  <template #header>
    <div class="flex justify-between items-center">
      <span>素材库管理</span>
      <el-upload :action="uploadUrl" :headers="headers" :data="uploadData" @success="onUploadSuccess">
        <el-button type="primary">上传素材</el-button>
      </el-upload>
    </div>
  </template>
  <el-row :gutter="16" class="mb-4">
    <el-col :span="5">
      <el-input v-model="searchKey" placeholder="搜索名称/标签" @input="loadList" clearable/>
    </el-col>
    <el-col :span="4">
      <el-select v-model="filterCat" placeholder="分类筛选" @change="loadList" clearable>
        <el-option label="人物" value="人物"/>
        <el-option label="悬疑" value="悬疑"/>
        <el-option label="温情" value="温情"/>
      </el-select>
    </el-col>
    <el-col :span="6">
      <el-radio-group v-model="tabType" @change="loadList">
        <el-radio-button label="avatar">数字人</el-radio-button>
        <el-radio-button label="background">背景图</el-radio-button>
        <el-radio-button label="bgm">BGM</el-radio-button>
      </el-radio-group>
    </el-col>
  </el-row>

  <el-row gutter="16">
    <el-col :span="6" v-for="item in list" :key="item.id">
      <el-card shadow="hover">
        <div v-if="tabType==='bgm'">
          <p>{{item.name}}</p>
          <audio controls :src="item.url" style="width:100%"/>
          <p>时长：{{item.duration?.toFixed(1)}}s</p>
        </div>
        <div v-else>
          <img :src="item.url" style="width:100%;height:160px;object-fit:cover"/>
          <p>{{item.name}}</p>
        </div>
        <div class="text-xs text-gray-500">分类：{{item.category || '-'}}</div>
        <div class="text-xs text-gray-500">标签：{{item.tags || '-'}}</div>
        <div class="mt-2">
          <el-button size="small" @click="openEditMeta(item)">编辑分类标签</el-button>
          <el-button size="small" type="danger" @click="del(item.id)">删除</el-button>
        </div>
      </el-card>
    </el-col>
  </el-row>

  <el-dialog v-model="editMetaDialog" title="编辑素材元信息">
    <el-form :model="metaForm">
      <el-form-item label="分类">
        <el-input v-model="metaForm.category"/>
      </el-form-item>
      <el-form-item label="标签（逗号分隔）">
        <el-input v-model="metaForm.tags"/>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="editMetaDialog=false">取消</el-button>
      <el-button type="primary" @click="saveMeta">保存</el-button>
    </template>
  </el-dialog>
</el-card>
</template>
<script setup lang="ts">
import {ref, onMounted} from "vue";
import request from "@/utils/request";
import { ElMessage } from "element-plus";
const tabType = ref("avatar")
const searchKey = ref("")
const filterCat = ref("")
const list = ref<any[]>([])
const uploadUrl = ref("/api/v1/material/upload")
const uploadData = ref({name:"", material_type:"avatar", category:"", tags:""})
const headers = ref({Authorization:""})

const editMetaDialog = ref(false)
const metaForm = ref({id:0, category:"", tags:""})

function loadList(){
  request.get("/api/v1/material/list", {
    params:{material_type:tabType.value, keyword:searchKey.value, category:filterCat.value}
  }).then(r=>list.value=r.data.items)
}
function onUploadSuccess(){
  ElMessage.success("上传成功")
  loadList()
}
async function del(id:number){
  await request.delete(`/api/v1/material/${id}`)
  ElMessage.success("已删除")
  loadList()
}
function openEditMeta(item:any){
  metaForm.value = {id:item.id, category:item.category, tags:item.tags}
  editMetaDialog.value = true
}
async function saveMeta(){
  await request.post(`/api/v1/material/${metaForm.value.id}/meta`, {
    category: metaForm.value.category, tags: metaForm.value.tags
  })
  editMetaDialog.value = false
  ElMessage.success("更新成功")
  loadList()
}
onMounted(()=>loadList())
</script>

