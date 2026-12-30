<template>
  <el-card title="兑换码充值">
    <el-input v-model="code" placeholder="输入兑换码" style="width:320px" />
    <el-button type="primary" @click="submitRedeem" style="margin-left:10px">立即兑换</el-button>
  </el-card>
</template>
<script setup lang="ts">
import {ref} from 'vue'
import {useRedeemCode} from '@/api/redeem'
import {ElMessage} from 'element-plus'
const code = ref('')
async function submitRedeem(){
  const res = await useRedeemCode(code.value)
  ElMessage.success(`兑换成功！+${res.data.add_render_minutes}分钟渲染时长，+${res.data.add_storage_gb}GB存储`)
  code.value = ''
}
</script>
