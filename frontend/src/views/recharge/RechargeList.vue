<template>
  <div class="page-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>充值订单</span>
          <el-button type="primary" @click="openDialog">新增订单</el-button>
        </div>
      </template>
      <el-form :model="searchForm" inline>
        <el-form-item label="订单号">
          <el-input v-model="searchForm.order_no" clearable />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="searchForm.status" clearable placeholder="全部">
            <el-option label="待支付" value="pending"/>
            <el-option label="已完成" value="success"/>
            <el-option label="失败" value="fail"/>
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="loadData">查询</el-button>
          <el-button @click="resetSearch">重置</el-button>
        </el-form-item>
      </el-form>
      <el-table :data="tableData" border stripe v-loading="loading">
        <el-table-column prop="id" label="ID" width="80" />
        <el-table-column prop="order_no" label="订单号" />
        <el-table-column prop="tenant_id" label="租户ID" />
        <el-table-column prop="user_id" label="用户ID" />
        <el-table-column prop="amount" label="金额" />
        <el-table-column prop="status" label="状态" />
        <el-table-column prop="pay_method" label="支付方式" />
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

    <el-dialog v-model="dialogVisible" title="新增充值订单">
      <el-form :model="formData" label-width="100px">
        <el-form-item label="租户ID">
          <el-input v-model="formData.tenant_id"/>
        </el-form-item>
        <el-form-item label="用户ID">
          <el-input v-model="formData.user_id"/>
        </el-form-item>
        <el-form-item label="金额">
          <el-input v-model="formData.amount" type="number"/>
        </el-form-item>
        <el-form-item label="支付方式">
          <el-select v-model="formData.pay_method">
            <el-option label="微信" value="wechat"/>
            <el-option label="支付宝" value="alipay"/>
          </el-select>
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
import { getRechargeList, createRechargeOrder } from "@/api/recharge";
import { ElMessage } from "element-plus";

const tableData = ref([]);
const loading = ref(false);
const total = ref(0);
const page = ref({ page:1, size:10 });
const searchForm = ref({ order_no:"", status:"" });
const dialogVisible = ref(false);
const formData = ref({ tenant_id:"", user_id:"", amount:"", pay_method:"" });

const loadData = async () => {
  loading.value = true;
  try {
    const params = { ...searchForm.value, page:page.value.page, size:page.value.size };
    const res = await getRechargeList(params);
    tableData.value = res.data?.list || [];
    total.value = res.data?.total || 0;
  } finally {
    loading.value = false;
  }
};
const resetSearch = () => {
  searchForm.value = { order_no:"", status:"" };
  page.value.page = 1;
  loadData();
};
const openDialog = () => {
  formData.value = { tenant_id:"", user_id:"", amount:"", pay_method:"" };
  dialogVisible.value = true;
};
const submit = async () => {
  await createRechargeOrder(formData.value);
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

