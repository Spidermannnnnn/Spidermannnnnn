<template>
  <div class="upload-wrap">
    <el-upload
      :action="uploadUrl"
      :headers="authHeader"
      :on-success="handleSuccess"
      :on-error="handleError"
      :before-upload="beforeUpload"
      drag
    >
      <el-icon class="upload-icon"><Upload /></el-icon>
      <div class="text">鐐瑰嚮鎴栨嫋鎷芥枃浠朵笂浼?/div>
    </el-upload>
    <div v-if="fileUrl" class="preview">
      <img v-if="isImage" :src="fileUrl" style="max-width:240px" />
      <a v-else :href="fileUrl" target="_blank">{{ fileUrl }}</a>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from "vue";
import { Upload } from "@element-plus/icons-vue";

const props = defineProps({
  type: {
    type: String,
    default: "file", // avatar / file
  },
});
const emit = defineEmits(["update:url", "success"]);

const token = ref(localStorage.getItem("token") || "test-token-123456");
const fileUrl = ref("");

const uploadUrl = computed(() => {
  return props.type === "avatar"
    ? "/api/v1/upload/avatar"
    : "/api/v1/upload/file";
});
const authHeader = computed(() => ({
  Authorization: `Bearer ${token.value}`,
}));
const isImage = computed(() => {
  if (!fileUrl.value) return false;
  return /\.(png|jpg|jpeg|gif|webp)$/i.test(fileUrl.value);
});

const beforeUpload = (raw) => {
  console.log("寰呬笂浼犳枃浠讹細", raw);
  return true;
};
const handleSuccess = (res) => {
  fileUrl.value = res.url;
  emit("update:url", res.url);
  emit("success", res);
  console.log("涓婁紶鎴愬姛", res);
};
const handleError = (err) => {
  console.error("涓婁紶澶辫触", err);
};
</script>

<style scoped>
.upload-wrap {
  width: 320px;
}
.upload-icon {
  font-size: 48px;
  color: #409eff;
}
.text {
  margin-top: 8px;
  color: #666;
}
.preview {
  margin-top: 12px;
}
</style>

