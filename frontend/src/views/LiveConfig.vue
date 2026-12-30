<template>
  <el-card title="直播限流参数配置">
    <el-table :data="tableData" border>
      <el-table-column prop="key" label="配置key" />
      <el-table-column prop="value" label="数值">
        <template #default="scope">
          <el-input v-model="scope.row.value" @change="save(scope.row)"/>
        </template>
      </el-table-column>
      <el-table-column prop="remark" label="说明" />
    </el-table>
  </el-card>
</template>
<script setup lang="ts">
import {ref,onMounted} from 'vue'
import {getLiveConfig, saveLiveConfig} from '@/api/live_config'
const tableData = ref<any[]>([])
async function load(){
  const res = await getLiveConfig()
  tableData.value = res.data
}
async function save(row:any){
  await saveLiveConfig(row)
}
onMounted(load)
</script>
