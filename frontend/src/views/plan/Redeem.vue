<template>
  <el-card>
    <template #header>
      <span>兑换码核销</span>
    </template>
    <el-form :model="form" label-width="100px">
      <el-form-item label="租户ID">
        <el-input v-model.number="form.tenant_id"/>
      </el-form-item>
      <el-form-item label="兑换码">
        <el-input v-model="form.code"/>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="submit">核销</el-button>
      </el-form-item>
    </el-form>
  </el-card>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { ElMessage } from "element-plus";
import { redeemCode } from "@/api/plan";
const form = ref({
  tenant_id: 1,
  code: ""
})
async function submit() {
  await redeemCode(form.value)
  ElMessage.success("兑换成功")
  form.value.code = ""
}
</script>

