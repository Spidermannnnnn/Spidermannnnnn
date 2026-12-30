<template>
  <el-card>
    <template #header>CPS分销管理</template>
    <el-form :model="formLink">
      <el-form-item label="推广人ID">
        <el-input v-model.number="formLink.promoter_id"/>
      </el-form-item>
      <el-form-item label="绑定剧本ID">
        <el-input v-model.number="formLink.target_script_id"/>
      </el-form-item>
      <el-button type="primary" @click="genLink">生成推广链接</el-button>
    </el-form>
    <el-divider/>
    <el-table :data="linkList" border>
      <el-table-column prop="code" label="推广码"/>
      <el-table-column prop="click_count" label="点击量"/>
      <el-table-column prop="target_script_id" label="剧本ID"/>
    </el-table>
  </el-card>
</template>
<script setup lang="ts">
import {ref, onMounted} from "vue";
import request from "@/utils/request";
const formLink = ref({promoter_id:1, target_script_id:1})
const linkList = ref<any[]>([])

async function genLink(){
  const r = await request.post("/api/v1/cps/link", formLink.value)
  console.log(r.data)
}
async function loadLink(){
  const r = await request.get("/api/v1/cps/link")
  linkList.value = r.data.data
}
onMounted(loadLink)
</script>

