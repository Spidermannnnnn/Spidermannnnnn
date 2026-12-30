﻿﻿﻿﻿﻿<template>
  <div class="bgm-page">
    <div class="bgm-header">
      <el-button type="primary" @click="uploadVisible=true">上传BGM</el-button>
    </div>
    <el-table :data="bgmList" border stripe>
      <el-table-column prop="name" label="BGM名称" />
      <el-table-column prop="duration" label="时长(秒)" />
      <el-table-column prop="remark" label="备注" />
      <el-table-column label="试听">
        <template #default="scope">
          <audio :src="scope.row.url" controls></audio>
        </template>
      </el-table-column>
      <el-table-column label="操作">
        <template #default="scope">
          <el-button size="small" type="danger" @click="delBgm(scope.row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-empty v-if="bgmList.length===0" description="暂无BGM"></el-empty>

    <el-dialog v-model="uploadVisible" title="上传背景音乐" width="500px">
      <el-form :model="form">
        <el-form-item label="名称">
          <el-input v-model="form.name"/>
        </el-form-item>
        <el-form-item label="时长(秒)">
          <el-input-number v-model="form.duration"/>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.remark" type="textarea"/>
        </el-form-item>
        <el-form-item label="音频文件">
          <el-upload ref="uploadRef" :auto-upload="false" :on-change="onFileChange" accept="audio/*">
            <el-button>选择音频</el-button>
          </el-upload>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uploadVisible=false">取消</el-button>
        <el-button type="primary" @click="submitUpload">确认上传</el-button>
      </template>
    </el-dialog>
  </div>
</template>
<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage } from "element-plus";
import { getBgmListApi, uploadBgmApi, deleteBgmApi } from "@/api/bgm";

const bgmList = ref<any[]>([]);
const uploadVisible = ref(false);
const uploadRef = ref<any>(null);
const fileRaw = ref<File|null>(null);
const form = ref({
  name:"",
  duration:30,
  remark:""
});

const loadList = async ()=>{
  bgmList.value = await getBgmListApi();
};
const onFileChange = (file:any)=>{
  fileRaw.value = file.raw;
};
const submitUpload = async ()=>{
  if(!fileRaw.value) { ElMessage.warning("请选择音频");return; }
  const fd = new FormData();
  fd.append("file", fileRaw.value);
  fd.append("name", form.value.name);
  fd.append("duration", String(form.value.duration));
  fd.append("remark", form.value.remark);
  await uploadBgmApi(fd);
  ElMessage.success("上传成功");
  uploadVisible.value = false;
  form.value = {name:"",duration:30,remark:""};
  fileRaw.value = null;
  loadList();
};
const delBgm = async (id:string)=>{
  await deleteBgmApi(id);
  ElMessage.success("已删除");
  loadList();
};
onMounted(()=>loadList());
</script>
<style scoped>
.bgm-page {padding:16px;}
.bgm-header {margin-bottom:16px;}
audio {height:32px;}
</style>

