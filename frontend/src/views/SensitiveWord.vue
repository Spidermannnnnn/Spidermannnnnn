<template>
  <el-card title="敏感词管理（自动替换为*，不拦截）">
    <el-row class="mb-4">
      <el-button type="primary" @click="openDialog">新增敏感词</el-button>
    </el-row>
    <el-table :data="tableData" border>
      <el-table-column prop="id" label="ID" width="80"/>
      <el-table-column prop="word" label="敏感词"/>
      <el-table-column prop="enable" label="启用">
        <template #default="scope">
          <el-switch v-model="scope.row.enable" @change="saveRow(scope.row)"/>
        </template>
      </el-table-column>
      <el-table-column label="操作">
        <template #default="scope">
          <el-button size="small" @click="editRow(scope.row)">编辑</el-button>
          <el-button size="small" type="danger" @click="del(scope.row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-model:current-page="page" v-model:page-size="size" :total="total" @change="load"/>
  </el-card>

  <el-dialog v-model="dialogVisible" title="敏感词">
    <el-form :model="form">
      <el-form-item label="敏感词">
        <el-input v-model="form.word"/>
      </el-form-item>
      <el-form-item label="启用">
        <el-switch v-model="form.enable"/>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="dialogVisible=false">取消</el-button>
      <el-button type="primary" @click="submit">保存</el-button>
    </template>
  </el-dialog>
</template>
<script setup lang="ts">
import {ref, onMounted} from 'vue'
import {getSensitiveList, addSensitiveWord, updateSensitiveWord, delSensitiveWord} from '@/api/sensitive'
const tableData = ref<any[]>([])
const page = ref(1)
const size = ref(20)
const total = ref(0)
const dialogVisible = ref(false)
const editId = ref<number|null>(null)
const form = ref({word:'', enable:true})

async function load(){
  const res = await getSensitiveList({page:page.value, size:size.value})
  tableData.value = res.data
  total.value = res.data.length
}
function openDialog(){
  editId.value = null
  form.value = {word:'', enable:true}
  dialogVisible.value = true
}
function editRow(row:any){
  editId.value = row.id
  form.value = {...row}
  dialogVisible.value = true
}
async function submit(){
  if(editId.value){
    await updateSensitiveWord(editId.value, form.value)
  }else{
    await addSensitiveWord(form.value)
  }
  dialogVisible.value = false
  await load()
}
async function saveRow(row:any){
  await updateSensitiveWord(row.id, {word:row.word, enable:row.enable})
}
async function del(id:number){
  await delSensitiveWord(id)
  await load()
}
onMounted(load)
</script>
