<template>
  <el-card>
    <template #header>
      <div class="flex justify-between">
        <span>画布列表</span>
        <el-button type="primary" @click="handleCreate">新建画布</el-button>
      </div>
    </template>
    <el-table :data="list" border>
      <el-table-column label="画布名称" prop="title" />
      <el-table-column label="创建时间" prop="created_at" />
      <el-table-column label="更新时间" prop="updated_at" />
      <el-table-column label="操作">
        <template #default="scope">
          <el-button link @click="openEdit(scope.row.id)">编辑</el-button>
          <el-button link type="danger" @click="handleDel(scope.row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-model:current-page="page" v-model:page-size="size" :total="total" @change="loadList" class="mt-4"/>
  </el-card>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { getCanvasList, createCanvas, deleteCanvas } from '@/api/canvas'
import { ElMessage, ElMessageBox } from 'element-plus'
const router = useRouter()
const tenantId = ref(1)
const userId = ref(1)
const list = ref<any[]>([])
const page = ref(1)
const size = ref(10)
const total = ref(0)

async function loadList() {
  const res = await getCanvasList({ tenant_id: tenantId.value, user_id: userId.value, page: page.value, size: size.value })
  list.value = res.data.list
  total.value = res.data.total
}

async function handleCreate() {
  const res = await createCanvas({ tenant_id: tenantId.value, user_id: userId.value, title: "新剧本" })
  ElMessage.success("创建成功")
  router.push({ path: "/canvas", query: { id: res.data.id } })
}

function openEdit(id: number) {
  router.push({ path: "/canvas", query: { id } })
}

async function handleDel(id: number) {
  await ElMessageBox.confirm("确定删除？")
  await deleteCanvas(id, { tenant_id: tenantId.value, user_id: userId.value })
  ElMessage.success("删除成功")
  await loadList()
}

onMounted(()=>loadList())
</script>

