<template>
<div class="rbac-page dark-page">
  <div class="page-header">
    <h2>子账号 & 权限管理</h2>
    <el-button type="primary" @click="openAdd">新增子账号</el-button>
  </div>
  <el-table :data="userList" stripe>
    <el-table-column prop="username" label="账号"/>
    <el-table-column prop="role" label="角色"/>
    <el-table-column prop="is_active" label="启用">
      <template #default="scope">
        <el-switch v-model="scope.row.is_active" @change="toggleStatus(scope.row)"/>
      </template>
    </el-table-column>
    <el-table-column label="操作">
      <template #default="scope">
        <el-button link @click="edit(scope.row)">编辑权限</el-button>
      </template>
    </el-table-column>
  </el-table>
</div>
</template>
<script setup>
import {ref,onMounted} from 'vue'
import {getSubUserList, toggleUserStatus} from '@/api/rbac'
const userList = ref([])
const load = async ()=> userList.value = await getSubUserList()
const toggleStatus = async (row)=> await toggleUserStatus(row.id, row.is_active)
onMounted(()=> load())
</script>
<style scoped>
.dark-page{padding:16px;color:#eee}
</style>

