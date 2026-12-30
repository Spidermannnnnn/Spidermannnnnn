<template>
  <div class="tenant-page">
    <div class="tenant-header">
      <el-button type="primary" @click="openCreate">新增租户</el-button>
    </div>
    <el-table :data="tenantList" border stripe v-loading="loading">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="name" label="租户名称" />
      <el-table-column prop="contact_email" label="联系邮箱" />
      <el-table-column prop="is_active" label="状态" width="100">
        <template #default="scope">
          <el-tag :type="scope.row.is_active ? 'success' : 'danger'">
            {{ scope.row.is_active ? "启用" : "禁用" }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="创建时间" width="200" />
      <el-table-column label="操作" width="180">
        <template #default="scope">
          <el-button size="small" @click="openEdit(scope.row)">编辑</el-button>
          <el-button size="small" type="danger" @click="delTenant(scope.row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-empty v-if="tenantList.length === 0" description="暂无租户" />

    <el-dialog v-model="editVisible" :title="editId ? '编辑租户' : '新增租户'" width="520px">
      <el-form :model="form" label-width="90px">
        <el-form-item label="租户名称">
          <el-input v-model="form.name" maxlength="100" />
        </el-form-item>
        <el-form-item label="联系邮箱">
          <el-input v-model="form.contact_email" placeholder="用于合规通知与对账" />
        </el-form-item>
        <el-form-item label="状态">
          <el-switch v-model="form.is_active" active-text="启用" inactive-text="禁用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="editVisible = false">取消</el-button>
        <el-button type="primary" @click="saveTenant">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { getTenantListApi, saveTenantApi, deleteTenantApi } from "@/api/tenant";

const tenantList = ref<any[]>([]);
const loading = ref(false);
const editVisible = ref(false);
const editId = ref<number | null>(null);
const form = ref({ name: "", contact_email: "", is_active: true });

async function loadList() {
  loading.value = true;
  try {
    const res: any = await getTenantListApi();
    tenantList.value = Array.isArray(res) ? res : res.items || [];
  } finally {
    loading.value = false;
  }
}

function openCreate() {
  editId.value = null;
  form.value = { name: "", contact_email: "", is_active: true };
  editVisible.value = true;
}

function openEdit(row: any) {
  editId.value = row.id;
  form.value = {
    name: row.name || "",
    contact_email: row.contact_email || "",
    is_active: !!row.is_active,
  };
  editVisible.value = true;
}

async function saveTenant() {
  if (!form.value.name.trim()) {
    ElMessage.warning("请输入租户名称");
    return;
  }
  await saveTenantApi({ id: editId.value, ...form.value });
  ElMessage.success("保存成功");
  editVisible.value = false;
  loadList();
}

async function delTenant(id: number) {
  await ElMessageBox.confirm("确定删除该租户？");
  await deleteTenantApi(id);
  ElMessage.success("已删除");
  loadList();
}

onMounted(loadList);
</script>

<style scoped>
.tenant-page {
  padding: 16px;
}
.tenant-header {
  margin-bottom: 16px;
}
</style>
