<template>
  <div class="asset-page">
    <div class="asset-header">
      <el-button type="primary" @click="uploadVisible=true">上传素材</el-button>
      <el-select v-model="filterType" clearable placeholder="素材类型" @change="loadList">
        <el-option label="图片" value="image"/>
        <el-option label="视频" value="video"/>
        <el-option label="音频" value="audio"/>
      </el-select>
    </div>
    <el-table :data="assetList" border stripe>
      <el-table-column prop="name" label="素材名称"/>
      <el-table-column prop="asset_type" label="类型"/>
      <el-table-column prop="url" label="预览链接"/>
      <el-table-column prop="created_at" label="上传时间"/>
      <el-table-column label="操作">
        <template #default="scope">
          <el-button size="small" @click="previewAsset(scope.row)">预览</el-button>
          <el-button size="small" type="danger" @click="delAsset(scope.row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-empty v-if="assetList.length === 0" description="暂无素材"/>

    <el-dialog v-model="uploadVisible" title="上传素材" width="500px">
      <el-upload
        action=""
        :http-request="handleUpload"
        :show-file-list="false"
      >
        <el-button type="primary">选择文件</el-button>
      </el-upload>
    </el-dialog>

    <el-dialog v-model="previewVisible" title="素材预览" width="700px">
      <div v-if="currentAsset.asset_type === 'image'">
        <img :src="currentAsset.url" style="width:100%" />
      </div>
      <div v-if="currentAsset.asset_type === 'video'">
        <video :src="currentAsset.url" controls style="width:100%"></video>
      </div>
      <div v-if="currentAsset.asset_type === 'audio'">
        <audio :src="currentAsset.url" controls />
      </div>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage } from "element-plus";
import { getAssetListApi, uploadAssetApi, deleteAssetApi } from "@/api/asset";

const assetList = ref<any[]>([]);
const filterType = ref("");
const uploadVisible = ref(false);
const previewVisible = ref(false);
const currentAsset = ref<any>({});

const loadList = async () => {
  const res = await getAssetListApi();
  if (filterType.value) {
    assetList.value = res.filter((i: any) => i.asset_type === filterType.value);
  } else {
    assetList.value = res;
  }
};

const handleUpload = async (opt: any) => {
  const fd = new FormData();
  fd.append("file", opt.file);
  await uploadAssetApi(fd);
  ElMessage.success("上传成功");
  uploadVisible.value = false;
  loadList();
};

const previewAsset = (row: any) => {
  currentAsset.value = row;
  previewVisible.value = true;
};

const delAsset = async (id: string) => {
  await deleteAssetApi(id);
  ElMessage.success("删除成功");
  loadList();
};

onMounted(() => loadList());
</script>

<style scoped>
.asset-page {padding:16px;}
.asset-header {margin-bottom:16px;display:flex;gap:12px;align-items:center;}
</style>

