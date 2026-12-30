<template>
  <div class="script-page">
    <div class="script-header">
      <el-button type="primary" @click="editVisible=true">新建脚本</el-button>
    </div>
    <el-table :data="scriptList" border stripe>
      <el-table-column prop="title" label="脚本标题" />
      <el-table-column prop="topic" label="主题" />
      <el-table-column prop="created_at" label="创建时间" />
      <el-table-column label="操作">
        <template #default="scope">
          <el-button size="small" @click="openEdit(scope.row)">编辑</el-button>
          <el-button size="small" type="danger" @click="delScript(scope.row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-empty v-if="scriptList.length===0" description="暂无短剧脚本" />

    <el-dialog v-model="editVisible" title="脚本编辑" width="650px">
      <el-form :model="form">
        <el-form-item label="标题">
          <el-input v-model="form.title"/>
        </el-form-item>
        <el-form-item label="简介">
          <el-input v-model="form.topic" type="textarea"/>
        </el-form-item>
        <el-form-item label="正文剧本">
          <el-input v-model="form.content" type="textarea" rows="10"/>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible=false">取消</el-button>
        <el-button type="primary" @click="saveScript">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage } from "element-plus";
import { getScriptListApi, saveScriptApi, deleteScriptApi } from "@/api/script";

const scriptList = ref<any[]>([]);
const editVisible = ref(false);
const editId = ref("");
const form = ref({
  title: "",
  topic: "",
  content: ""
});

const loadList = async () => {
  const res: any = await getScriptListApi();
  scriptList.value = Array.isArray(res) ? res : (res.items || res.list || []);
};
const openEdit = (row: any) => {
  editId.value = row.id;
  form.value = {
    title: row.title,
    topic: row.topic,
    content: row.content
  };
  editVisible.value = true;
};
const saveScript = async () => {
  await saveScriptApi({id: editId.value || null, ...form.value});
  ElMessage.success("保存成功");
  editVisible.value = false;
  editId.value = "";
  form.value = {title:"",topic:"",content:""};
  loadList();
};
const delScript = async (id: string) => {
  await deleteScriptApi(id);
  ElMessage.success("已删除脚本");
  loadList();
};
onMounted(()=>loadList());
</script>

<style scoped>
.script-page {padding:16px;}
.script-header {margin-bottom:16px;}
</style>

