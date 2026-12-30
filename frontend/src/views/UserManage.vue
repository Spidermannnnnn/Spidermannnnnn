<template>
  <div class="user-wrap">
    <el-row class="header-row">
      <el-col :span="12">
        <el-input
          v-model="searchKey"
          placeholder="搜索账号 / 昵称"
          style="width: 260px"
          clearable
          @keyup.enter="fetchList"
        />
        <el-button type="primary" @click="fetchList" style="margin-left: 12px">查询</el-button>
      </el-col>
      <el-col :span="12" style="text-align: right">
        <el-button type="primary" @click="openAddDialog">新增用户</el-button>
      </el-col>
    </el-row>

    <el-table :data="tableData" border stripe style="width: 100%; margin-top: 16px">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="username" label="账号" />
      <el-table-column prop="nickname" label="昵称">
        <template #default="scope">{{ scope.row.nickname || "—" }}</template>
      </el-table-column>
      <el-table-column label="角色" width="140">
        <template #default="scope">
          <el-tag :type="scope.row.role === 'admin' ? 'danger' : 'primary'">
            {{ scope.row.role_name || (scope.row.role === 'admin' ? '全局管理员' : '普通用户') }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="scope">
          <el-tag :type="scope.row.is_active ? 'success' : 'info'">
            {{ scope.row.is_active ? '启用' : '禁用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="创建时间" />
      <el-table-column label="操作" width="180">
        <template #default="scope">
          <el-button
            size="small"
            :disabled="scope.row.username === currentUsername"
            @click="openEditDialog(scope.row)"
          >编辑</el-button>
          <el-button
            size="small"
            type="danger"
            :disabled="scope.row.username === currentUsername"
            @click="delUser(scope.row)"
          >删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      v-model:current-page="page"
      v-model:page-size="pageSize"
      :total="total"
      layout="total, sizes, prev, pager, next, jumper"
      :page-sizes="[10, 20, 50]"
      @change="fetchList"
      style="margin-top: 16px"
    />

    <el-dialog v-model="dialogVisible" :title="editId ? '编辑用户' : '新增用户'" width="500px">
      <el-form ref="formRef" :model="form" label-width="100px">
        <el-form-item label="账号" prop="username">
          <el-input v-model="form.username" :disabled="!!editId" placeholder="字母开头，3-20 位" />
        </el-form-item>
        <el-form-item label="昵称" prop="nickname">
          <el-input v-model="form.nickname" maxlength="64" />
        </el-form-item>
        <el-form-item :label="editId ? '重置密码' : '密码'" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            :placeholder="editId ? '留空表示不修改密码' : '8-64 位，含字母和数字'"
          />
        </el-form-item>
        <el-form-item label="角色" prop="role">
          <el-select v-model="form.role" style="width: 100%">
            <el-option label="全局管理员" value="admin" />
            <el-option label="普通用户" value="user" />
          </el-select>
        </el-form-item>
        <el-form-item label="状态" prop="is_active" v-if="editId">
          <el-select v-model="form.is_active" style="width: 100%">
            <el-option label="启用" :value="true" />
            <el-option label="禁用" :value="false" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { getUserList, createUser, updateUser, deleteUser } from "@/api/user";
import { useUserStore } from "@/stores/user";
import { ElMessage, ElMessageBox } from "element-plus";
import type { FormInstance } from "element-plus";

const userStore = useUserStore();
const currentUsername = userStore.username;

const searchKey = ref("");
const page = ref(1);
const pageSize = ref(10);
const total = ref(0);
const tableData = ref<any[]>([]);
const dialogVisible = ref(false);
const formRef = ref<FormInstance>();
const editId = ref<number | null>(null);

const emptyForm = () => ({
  username: "",
  nickname: "",
  password: "",
  role: "user",
  is_active: true,
});
const form = ref(emptyForm());

const fetchList = async () => {
  const res: any = await getUserList({
    page: page.value,
    page_size: pageSize.value,
    keyword: searchKey.value || undefined,
  });
  const data = res?.items ? res : res?.data;
  tableData.value = data?.items || [];
  total.value = data?.total || 0;
};

const openAddDialog = () => {
  editId.value = null;
  form.value = emptyForm();
  dialogVisible.value = true;
};

const openEditDialog = (row: any) => {
  editId.value = row.id;
  form.value = {
    username: row.username,
    nickname: row.nickname || "",
    password: "",
    role: row.role || "user",
    is_active: !!row.is_active,
  };
  dialogVisible.value = true;
};

const validatePassword = (pwd: string): boolean => {
  if (!pwd) return true; // 编辑留空不修改
  return pwd.length >= 8 && pwd.length <= 64 && /[A-Za-z]/.test(pwd) && /\d/.test(pwd) && !/\s/.test(pwd);
};

const submitForm = async () => {
  if (!formRef.value) return;
  await formRef.value.validate();

  if (!validatePassword(form.value.password)) {
    ElMessage.error("密码需 8-64 位，同时包含字母和数字，不含空格");
    return;
  }

  if (editId.value) {
    const payload: any = {
      nickname: form.value.nickname,
      role: form.value.role,
      is_active: form.value.is_active,
    };
    if (form.value.password) payload.password = form.value.password;
    await updateUser(editId.value, payload);
  } else {
    await createUser({
      username: form.value.username.trim(),
      password: form.value.password,
      nickname: form.value.nickname || undefined,
      role: form.value.role,
    });
  }
  ElMessage.success("保存成功");
  dialogVisible.value = false;
  fetchList();
};

const delUser = async (row: any) => {
  await ElMessageBox.confirm(`确认删除用户「${row.username}」吗？该操作不可恢复。`, "删除确认", {
    type: "warning",
  });
  await deleteUser(row.id);
  ElMessage.success("用户已删除");
  fetchList();
};

onMounted(() => fetchList());
</script>

<style scoped>
.header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
</style>
