<template>
  <el-card>
    <template #header>
      <div class="flex justify-between">
        <span>渲染任务列表</span>
        <el-select v-model="filterStatus" placeholder="全部状态" @change="loadList">
          <el-option label="全部" value="" />
          <el-option label="排队中" value="pending" />
          <el-option label="渲染中" value="running" />
          <el-option label="成功" value="success" />
          <el-option label="失败" value="failed" />
          <el-option label="已取消" value="cancelled" />
        </el-select>
      </div>
    </template>
    <el-table :data="list" border stripe>
      <el-table-column label="任务ID" prop="id" width="80" />
      <el-table-column label="标题" prop="title" />
      <el-table-column label="画布ID" prop="canvas_id" width="100" />
      <el-table-column label="状态" width="100">
        <template #default="scope">
          <el-tag :type="statusTagType(scope.row.status)">
            {{ statusText(scope.row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="进度" width="160">
        <template #default="scope">
          <el-progress v-if="scope.row.status === 'running'" :percentage="scope.row.progress || 0" :stroke-width="8" />
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column label="产物链接" prop="output_url" />
      <el-table-column label="创建时间" prop="created_at" width="180" />
      <el-table-column label="操作" width="260">
        <template #default="scope">
          <el-button link @click="openPreview(scope.row)" v-if="scope.row.status === 'success'">预览</el-button>
          <el-button link @click="downloadFile(scope.row)" v-if="scope.row.status === 'success'">下载</el-button>
          <el-button link @click="cancelTask(scope.row)" v-if="['pending','running'].includes(scope.row.status)">取消</el-button>
          <el-button link type="danger" @click="delTask(scope.row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-model:current-page="page" v-model:page-size="size" :total="total" @change="loadList" class="mt-4"/>
  </el-card>

  <el-dialog v-model="previewOpen" title="视频预览" width="800px">
    <video v-if="previewUrl" controls style="width:100%;max-height:500px">
      <source :src="previewUrl" type="video/mp4" />
    </video>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { getRenderList, cancelRenderTask, delRenderTask } from "@/api/render";

const tenantId = ref(1);
const userId = ref(1);
const filterStatus = ref("");
const list = ref<any[]>([]);
const page = ref(1);
const size = ref(10);
const total = ref(0);
const previewOpen = ref(false);
const previewUrl = ref("");
let timer: ReturnType<typeof setInterval> | null = null;

function statusText(s: string) {
  const map: Record<string, string> = {
    pending: "排队中", running: "渲染中", success: "成功", failed: "失败", cancelled: "已取消"
  };
  return map[s] || s;
}
function statusTagType(s: string) {
  const map: Record<string, string> = {
    pending: "info", running: "warning", success: "success", failed: "danger", cancelled: "info"
  };
  return map[s] || "info";
}

async function loadList() {
  const res = await getRenderList({
    tenant_id: tenantId.value, user_id: userId.value,
    page: page.value, size: size.value, status: filterStatus.value || undefined
  });
  list.value = res.data.list;
  total.value = res.data.total;
}

function openPreview(row: any) {
  previewUrl.value = row.output_url;
  previewOpen.value = true;
}
function downloadFile(row: any) {
  const a = document.createElement("a");
  a.href = row.output_url;
  a.download = row.title + ".mp4";
  a.click();
}
async function cancelTask(row: any) {
  await ElMessageBox.confirm("确定取消渲染任务？");
  await cancelRenderTask(row.id, { tenant_id: tenantId.value, user_id: userId.value });
  ElMessage.success("已取消");
  await loadList();
}
async function delTask(row: any) {
  await ElMessageBox.confirm("确定删除？");
  await delRenderTask(row.id, { tenant_id: tenantId.value, user_id: userId.value });
  ElMessage.success("删除成功");
  await loadList();
}

onMounted(() => {
  loadList();
  timer = setInterval(() => loadList(), 3000);
});
onUnmounted(() => {
  if(timer) clearInterval(timer);
});
</script>

