<template>
  <div class="avatar-page">
    <div class="avatar-header">
      <el-button type="primary" @click="uploadVisible=true">新增数字人</el-button>
    </div>
    <el-row :gutter="20">
      <el-col :span="6" v-for="item in avatarList" :key="item.id">
        <el-card shadow="hover" class="avatar-card">
          <div class="avatar-preview">
            <img v-if="item.cover" :src="item.cover" alt=""/>
            <span v-else>无封面</span>
          </div>
          <div class="avatar-info">
            <div class="name">{{item.name}}</div>
            <div class="meta">TTS:{{item.tts_voice}}</div>
            <div class="meta">ASR:{{item.asr_model}}</div>
          </div>
          <el-button size="small" type="danger" @click="delAvatar(item.id)">删除</el-button>
        </el-card>
      </el-col>
    </el-row>
    <el-empty v-if="avatarList.length===0" description="暂无数字人形象"></el-empty>

    <el-dialog v-model="uploadVisible" title="新增数字人" width="500px">
      <el-form :model="form">
        <el-form-item label="名称">
          <el-input v-model="form.name"/>
        </el-form-item>
        <el-form-item label="TTS音色">
          <el-select v-model="form.tts_voice" clearable style="width:100%" placeholder="留空跟随默认音色">
            <el-option v-for="v in voices" :key="v.voice_id" :label="v.name" :value="v.voice_id" />
          </el-select>
        </el-form-item>
        <el-form-item label="ASR模型">
          <el-input v-model="form.asr_model"/>
        </el-form-item>
        <el-form-item label="封面图">
          <el-upload ref="uploadRef" :auto-upload="false" :on-change="onFileChange" accept="image/*">
            <el-button>选择封面</el-button>
          </el-upload>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="uploadVisible=false">取消</el-button>
        <el-button type="primary" @click="submitAvatar">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage } from "element-plus";
import { getAvatarListApi, uploadAvatarApi, deleteAvatarApi } from "@/api/avatar";
import { getTtsVoiceList } from "@/api/tts";

const avatarList = ref<any[]>([]);
const uploadVisible = ref(false);
const uploadRef = ref<any>(null);
const fileRaw = ref<File|null>(null);
const voices = ref<any[]>([]);
const DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural";
const form = ref({
  name:"",
  tts_voice: DEFAULT_VOICE,
  asr_model:"qwen3-asr"
});

const loadVoices = async ()=>{
  try {
    const res = await getTtsVoiceList();
    voices.value = res?.items || [];
  } catch { voices.value = []; }
};
const loadList = async ()=>{
  avatarList.value = await getAvatarListApi();
};
const onFileChange = (file:any)=>{
  fileRaw.value = file.raw;
};
const submitAvatar = async ()=>{
  if(!fileRaw.value) { ElMessage.warning("请上传封面");return; }
  const fd = new FormData();
  fd.append("file", fileRaw.value);
  fd.append("name", form.value.name);
  fd.append("tts_voice", form.value.tts_voice);
  fd.append("asr_model", form.value.asr_model);
  await uploadAvatarApi(fd);
  ElMessage.success("新增成功");
  uploadVisible.value = false;
  form.value = {name:"",tts_voice:DEFAULT_VOICE,asr_model:"qwen3-asr"};
  fileRaw.value = null;
  loadList();
};
const delAvatar = async (id:string)=>{
  await deleteAvatarApi(id);
  ElMessage.success("已删除");
  loadList();
};
onMounted(()=>{ loadList(); loadVoices(); });
</script>
<style scoped>
.avatar-page {padding:16px;}
.avatar-header {margin-bottom:16px;}
.avatar-card {margin-bottom:16px;}
.avatar-preview {height:160px;display:flex;align-items:center;justify-content:center;background:#f5f7fa;border-radius:4px;overflow:hidden;}
.avatar-preview img {max-width:100%;max-height:100%;}
.name {font-weight:500;margin:4px 0;}
.meta {font-size:12px;color:#666;}
</style>

