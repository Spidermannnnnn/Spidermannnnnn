<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>租户订阅</span>
          <el-button type="primary" @click="openDialog">新增订阅</el-button>
        </div>
      </template>
      <el-form :model="searchForm" inline>
        <el-form-item label="租户ID">
          <el-input v-model="searchForm.tenant_id" clearable />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="searchForm.status" clearable placeholder="全部">
            <el-option label="正常" value="active"/>
            <el-option label="过期" value="expire"/>
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="loadData">查询</el-button>
          <el-button @click="resetSearch">重置</el-button>
        </el-form-item>
      </el-form>
      <el-table :data="tableData" border stripe v-loading="loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="tenant_id" label="租户ID" />
        <el-table-column prop="plan_id" label="套餐ID" />
        <el-table-column prop="start_at" label="开始时间" />
        <el-table-column prop="end_at" label="到期时间" />
        <el-table-column prop="status" label="状态" />
        <el-table-column prop="created_at" label="创建时间" />
      </el-table>
      <el-pagination
        v-model:current-page="page.page"
        v-model:page-size="page.size"
        :total="total"
        layout="total, sizes, prev, pager, next, jumper"
        @change="loadData"
        style="margin-top:16px"
      />
    </el-card>

    <el-dialog v-model="dialogVisible" title="新增租户订阅">
      <el-form :model="formData" label-width="100px">
        <el-form-item label="租户ID">
          <el-input v-model="formData.tenant_id"/>
        </el-form-item>
        <el-form-item label="套餐ID">
          <el-input v-model="formData.plan_id"/>
        </el-form-item>
        <el-form-item label="开始时间">
          <el-date-picker v-model="formData.start_at" type="datetime"/>
        </el-form-item>
        <el-form-item label="到期时间">
          <el-date-picker v-model="formData.end_at" type="datetime"/>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible=false">取消</el-button>
        <el-button type="primary" @click="submit">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>
<script setup>
import { ref, onMounted } from "vue";
import { getTenantSubList, createTenantSub } from "@/api/tenantSub";
import { ElMessage } from "element-plus";

const tableData = ref([]);
const loading = ref(false);
const total = ref(0);
const page = ref({ page:1, size:10 });
const searchForm = ref({ tenant_id:"", status:"" });
const dialogVisible = ref(false);
const formData = ref({ tenant_id:"", plan_id:"", start_at:"", end_at:"" });

const loadData = async () => {
  loading.value = true;
  try {
    const params = { ...searchForm.value, page:page.value.page, size:page.value.size };
    const res = await getTenantSubList(params);
    tableData.value = res.data?.list || [];
    total.value = res.data?.total || 0;
  } finally {
    loading.value = false;
  }
};
const resetSearch = () => {
  searchForm.value = { tenant_id:"", status:"" };
  page.value.page = 1;
  loadData();
};
const openDialog = () => {
  formData.value = { tenant_id:"", plan_id:"", start_at:"", end_at:"" };
  dialogVisible.value = true;
};
const submit = async () => {
  await createTenantSub(formData.value);
  dialogVisible.value = false;
  ElMessage.success("新增成功");
  loadData();
};
onMounted(() => loadData());
</script>
<style scoped>
.page-container { padding: 16px; }
.card-header { display: flex; justify-content: space-between; align-items: center; }
</style>

