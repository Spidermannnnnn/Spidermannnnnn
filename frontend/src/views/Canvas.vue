<template>
  <div class="canvas-page">
    <div class="page-head">
      <h3>画布管理</h3>
      <el-button type="primary" @click="openCreate">新建画布</el-button>
    </div>

    <el-table :data="list" v-loading="loading" border stripe>
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="title" label="标题" min-width="200" />
      <el-table-column prop="created_at" label="创建时间" width="200" />
      <el-table-column label="操作" width="240">
        <template #default="{ row }">
          <el-button size="small" @click="openEdit(row)">编辑</el-button>
          <el-button size="small" type="danger" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="dialog" :title="editing ? '编辑画布' : '新建画布'" width="560px">
      <el-form label-width="90px">
        <el-form-item label="标题">
          <el-input v-model="form.title" maxlength="80" show-word-limit />
        </el-form-item>
        <el-form-item v-if="editing" label="节点 JSON">
          <el-input v-model="form.nodes" type="textarea" :rows="6" />
        </el-form-item>
        <el-form-item v-if="editing" label="连线 JSON">
          <el-input v-model="form.edges" type="textarea" :rows="6" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" @click="submit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import {
  getCanvasList,
  getCanvasDetailApi,
  createCanvasApi,
  saveCanvasApi,
  deleteCanvasApi,
} from "@/api/canvas";

const list = ref<any[]>([]);
const loading = ref(false);
const dialog = ref(false);
const editing = ref<any>(null);
const form = ref({ title: "", nodes: "[]", edges: "[]" });

async function load() {
  loading.value = true;
  try {
    const res: any = await getCanvasList({ page: 1, size: 100 });
    list.value = Array.isArray(res) ? res : (res.list || res.items || []);
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  editing.value = null;
  form.value = { title: "", nodes: "[]", edges: "[]" };
  dialog.value = true;
}

async function openEdit(row: any) {
  const detail: any = await getCanvasDetailApi(row.id);
  editing.value = detail;
  form.value = {
    title: detail.title || "",
    nodes: detail.nodes || "[]",
    edges: detail.edges || "[]",
  };
  dialog.value = true;
}

async function submit() {
  if (!form.value.title.trim()) {
    ElMessage.warning("请输入画布标题");
    return;
  }
  let nodes: any[] = [];
  let edges: any[] = [];
  try {
    nodes = JSON.parse(form.value.nodes || "[]");
    edges = JSON.parse(form.value.edges || "[]");
  } catch {
    ElMessage.error("节点/连线必须是合法 JSON");
    return;
  }
  if (editing.value) {
    await saveCanvasApi(editing.value.id, {
      title: form.value.title,
      nodes,
      edges,
    });
    ElMessage.success("画布已保存");
  } else {
    await createCanvasApi({ title: form.value.title });
    ElMessage.success("画布已创建");
  }
  dialog.value = false;
  load();
}

async function remove(row: any) {
  await ElMessageBox.confirm(`确定删除画布「${row.title}」？`);
  await deleteCanvasApi(row.id);
  ElMessage.success("已删除");
  load();
}

onMounted(load);
</script>

<style scoped>
.canvas-page {
  padding: 16px;
}
.page-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}
.page-head h3 {
  margin: 0;
}
</style>
