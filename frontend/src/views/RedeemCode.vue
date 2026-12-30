<template>
  <div class="code-page">
    <div class="code-header">
      <el-button type="primary" @click="editVisible = true">生成兑换码</el-button>
    </div>
    <el-table :data="codeList" border stripe>
      <el-table-column prop="code" label="兑换码" />
      <el-table-column label="额度">
        <template #default="scope">
          渲染 {{ scope.row.add_render_minutes }} 分钟 · 存储 {{ scope.row.add_storage_gb }} GB
          <span v-if="scope.row.add_cloud_seconds"> · 云秒 {{ scope.row.add_cloud_seconds }}</span>
        </template>
      </el-table-column>
      <el-table-column label="是否已使用">
        <template #default="scope">
          <el-tag :type="scope.row.is_used ? 'danger' : 'success'">
            {{ scope.row.is_used ? "已使用" : "未使用" }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="expire_at" label="过期时间" />
      <el-table-column prop="created_at" label="生成时间" />
      <el-table-column label="操作" width="90">
        <template #default="scope">
          <el-button link type="danger" @click="removeCode(scope.row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-empty v-if="codeList.length === 0" description="暂无兑换码" />

    <el-dialog v-model="editVisible" title="生成兑换码" width="450px">
      <el-form :model="form" label-width="100px">
        <el-form-item label="渲染分钟">
          <el-input-number v-model="form.add_render_minutes" :min="0" />
        </el-form-item>
        <el-form-item label="存储 GB">
          <el-input-number v-model="form.add_storage_gb" :min="0" />
        </el-form-item>
        <el-form-item label="云秒">
          <el-input-number v-model="form.add_cloud_seconds" :min="0" />
        </el-form-item>
        <el-form-item label="过期时间">
          <el-date-picker v-model="form.expire_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" @click="createCode">生成</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { getRedeemCodeListApi, createRedeemCodeApi, deleteRedeemCodeApi } from "@/api/redeemCode";

const codeList = ref<any[]>([]);
const editVisible = ref(false);
const form = ref<any>({
  add_render_minutes: 100,
  add_storage_gb: 1,
  add_cloud_seconds: 0,
  expire_at: null,
});

const loadList = async () => {
  const res: any = await getRedeemCodeListApi();
  codeList.value = Array.isArray(res) ? res : res?.list || [];
};

const createCode = async () => {
  await createRedeemCodeApi(form.value);
  ElMessage.success("兑换码生成成功");
  editVisible.value = false;
  form.value = { add_render_minutes: 100, add_storage_gb: 1, add_cloud_seconds: 0, expire_at: null };
  loadList();
};

const removeCode = async (row: any) => {
  await ElMessageBox.confirm(`确定删除兑换码 ${row.code} 吗？已使用的码删除后不回滚额度。`, "提示", { type: "warning" });
  await deleteRedeemCodeApi(row.id);
  ElMessage.success("兑换码已删除");
  loadList();
};

onMounted(() => loadList());
</script>
<style scoped>
.code-page { padding: 16px; }
.code-header { margin-bottom: 16px; }
</style>
