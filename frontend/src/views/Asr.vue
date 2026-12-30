<template>
  <div class="asr-page">
    <div class="asr-header">
      <el-button type="primary" @click="uploadVisible=true">新建ASR任务</el-button>
    </div>
    <el-table :data="asrList" border stripe>
      <el-table-column prop="file_name" label="音频文件名" />
      <el-table-column prop="status" label="状态">
        <template #default="scope">
          <el-tag :type="asrTagType(scope.row.status)">{{ scope.row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="创建时间" />
      <el-table-column label="操作">
        <template #default="scope">
          <el-button size="small" @click="showResult(scope.row)">查看转写文本</el-button>
          <el-button size="small" type="danger" @click="delAsr(scope.row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-empty v-if="asrList.length===0" description="暂无ASR任务" />

    <el-dialog v-model="uploadVisible" title="提交语音转写" width="500px">
      <el-form>
        <el-form-item label="音频文件">
          <el-upload ref="uploadRef" :auto-upload="false" :on-change="onFileChange" accept="audio/*">
            <el-button>选择音频</el-button>
          </el-upload>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uploadVisible=false">取消</el-button>
        <el-button type="primary" @click="submitAsr">提交转写</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="resultVisible" title="转写结果" width="600px">
      <el-input v-model="resultText" type="textarea" rows="14" readonly />
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage } from "element-plus";
import { getAsrListApi, createAsrApi, deleteAsrApi } from "@/api/asr";

const asrList = ref<any[]>([]);
const uploadVisible = ref(false);
const resultVisible = ref(false);
const resultText = ref("");
const uploadRef = ref<any>(null);
const fileRaw = ref<File|null>(null);

const asrTagType = (s: string) => {
  if (s === "pending") return "info";
  if (s === "running") return "warning";
  if (s === "success") return "success";
  if (s === "failed") return "danger";
  return "info";
};

const loadList = async () => {
  asrList.value = await getAsrListApi();
};
const onFileChange = (file: any) => {
  fileRaw.value = file.raw;
};
const submitAsr = async () => {
  if (!fileRaw.value) {
    ElMessage.warning("请选择音频文件");
    return;
  }
  const fd = new FormData();
  fd.append("file", fileRaw.value);
  await createAsrApi(fd);
  ElMessage.success("ASR任务已提交");
  uploadVisible.value = false;
  fileRaw.value = null;
  loadList();
};
const showResult = (row: any) => {
  resultText.value = row.result || "暂无转写结果";
  resultVisible.value = true;
};
const delAsr = async (id: string) => {
  await deleteAsrApi(id);
  ElMessage.success("任务已删除");
  loadList();
};
onMounted(()=>loadList());
</script>

<style scoped>
.asr-page {padding:16px;}
.asr-header {margin-bottom:16px;}
</style>

