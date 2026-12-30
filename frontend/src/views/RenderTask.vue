<template>
  <div class="render-page">
    <div class="render-header">
      <el-space>
        <el-tag type="info">任务状态筛选</el-tag>
        <el-select v-model="filterStatus" clearable placeholder="全部状态" @change="loadList">
          <el-option label="排队中" value="pending" />
          <el-option label="渲染中" value="running" />
          <el-option label="成功" value="success" />
          <el-option label="失败" value="failed" />
        </el-select>
      </el-space>
    </div>
    <el-table :data="taskList" border stripe>
      <el-table-column prop="name" label="任务名称" />
      <el-table-column prop="status" label="状态">
        <template #default="scope">
          <el-tag :type="statusTagType(scope.row.status)">{{ scope.row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="创建时间" />
      <el-table-column label="操作">
        <template #default="scope">
          <el-button size="small" @click="showLog(scope.row)">查看日志</el-button>
          <el-button size="small" type="danger" @click="delTask(scope.row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-empty v-if="taskList.length === 0" description="暂无渲染任务" />

    <el-dialog v-model="logVisible" title="任务日志" width="600px">
      <el-input v-model="logText" type="textarea" rows="12" readonly />
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage } from "element-plus";
import { getRenderTaskListApi, deleteRenderTaskApi } from "@/api/renderTask";

const taskList = ref<any[]>([]);
const filterStatus = ref("");
const logVisible = ref(false);
const logText = ref("");

const statusTagType = (s: string) => {
  if (s === "pending") return "info";
  if (s === "running") return "warning";
  if (s === "success") return "success";
  if (s === "failed") return "danger";
  return "info";
};

const loadList = async () => {
  const res: any = await getRenderTaskListApi();
  const arr: any[] = Array.isArray(res) ? res : (res.items || res.list || []);
  if (filterStatus.value) {
    taskList.value = arr.filter((i: any) => i.status === filterStatus.value);
  } else {
    taskList.value = arr;
  }
};

const showLog = (row: any) => {
  logText.value = row.log || "暂无日志";
  logVisible.value = true;
};

const delTask = async (id: string) => {
  await deleteRenderTaskApi(id);
  ElMessage.success("已删除任务");
  loadList();
};

onMounted(() => loadList());
</script>

<style scoped>
.render-page {padding:16px;}
.render-header {margin-bottom:16px;}
</style>

