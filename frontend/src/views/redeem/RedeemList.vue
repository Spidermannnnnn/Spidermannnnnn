<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>兑换码管理</span>
          <el-button type="primary" @click="openDialog">生成兑换码</el-button>
        </div>
      </template>
      <el-form :model="searchForm" inline>
        <el-form-item label="兑换码">
          <el-input v-model="searchForm.code" clearable />
        </el-form-item>
        <el-form-item label="是否启用">
          <el-select v-model="searchForm.is_active" clearable placeholder="全部">
            <el-option label="启用" :value="true"/>
            <el-option label="禁用" :value="false"/>
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="loadData">查询</el-button>
          <el-button @click="resetSearch">重置</el-button>
        </el-form-item>
      </el-form>
      <el-table :data="tableData" border stripe v-loading="loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="code" label="兑换码" />
        <el-table-column prop="plan_id" label="套餐ID" />
        <el-table-column prop="quota" label="可兑换次数" />
        <el-table-column prop="used" label="已使用" />
        <el-table-column prop="is_active" label="是否启用" />
        <el-table-column prop="expired_at" label="过期时间" />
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

    <el-dialog v-model="dialogVisible" title="生成兑换码">
      <el-form :model="formData" label-width="100px">
        <el-form-item label="套餐ID">
          <el-input v-model="formData.plan_id"/>
        </el-form-item>
        <el-form-item label="可兑换次数">
          <el-input v-model="formData.quota" type="number"/>
        </el-form-item>
        <el-form-item label="过期时间">
          <el-date-picker v-model="formData.expired_at" type="datetime" placeholder="选择过期时间"/>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible=false">取消</el-button>
        <el-button type="primary" @click="submit">生成</el-button>
      </template>
    </el-dialog>
  </div>
</template>
<script setup>
import { ref, onMounted } from "vue";
import { getRedeemList, createRedeemCode } from "@/api/redeem";
import { ElMessage } from "element-plus";

const tableData = ref([]);
const loading = ref(false);
const total = ref(0);
const page = ref({ page:1, size:10 });
const searchForm = ref({ code:"", is_active:null });
const dialogVisible = ref(false);
const formData = ref({ plan_id:"", quota:1, expired_at:"" });

const loadData = async () => {
  loading.value = true;
  try {
    const params = { ...searchForm.value, page:page.value.page, size:page.value.size };
    const res = await getRedeemList(params);
    tableData.value = res.data?.list || [];
    total.value = res.data?.total || 0;
  } finally {
    loading.value = false;
  }
};
const resetSearch = () => {
  searchForm.value = { code:"", is_active:null };
  page.value.page = 1;
  loadData();
};
const openDialog = () => {
  formData.value = { plan_id:"", quota:1, expired_at:"" };
  dialogVisible.value = true;
};
const submit = async () => {
  await createRedeemCode(formData.value);
  dialogVisible.value = false;
  ElMessage.success("生成成功");
  loadData();
};
onMounted(() => loadData());
</script>
<style scoped>
.page-container { padding: 16px; }
.card-header { display: flex; justify-content: space-between; align-items: center; }
</style>

