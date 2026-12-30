<template>
  <el-card>
    <template #header>
      <div class="flex justify-between">
        <span>剧本管理列表</span>
        <el-button type="primary" @click="$router.push('/script-gen')">新建AI剧本</el-button>
      </div>
    </template>
    <el-table :data="tableData" border stripe>
      <el-table-column prop="id" label="ID" width="70"/>
      <el-table-column prop="title" label="剧本标题"/>
      <el-table-column prop="topic" label="主题"/>
      <el-table-column label="风格" width="100">
        <template #default="scope">
          {{ mapStyle(scope.row.style) }}
        </template>
      </el-table-column>
      <el-table-column prop="ep_count" label="集数" width="80"/>
      <el-table-column prop="created_at" label="创建时间" width="180"/>
      <el-table-column label="操作" width="280">
        <template #default="scope">
          <el-button size="small" @click="openView(scope.row)">查看</el-button>
          <el-button size="small" type="primary" @click="openEdit(scope.row)">编辑</el-button>
          <el-button size="small" type="success" @click="importCanvas(scope.row)">导入画布</el-button>
          <el-button size="small" type="danger" @click="del(scope.row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination
      v-model:current-page="page"
      v-model:page-size="size"
      :total="total"
      @change="loadList"
      style="margin-top:16px"
    />
  </el-card>

  <!-- 查看弹窗 -->
  <el-dialog v-model="viewDialog" title="剧本详情" width="70%">
    <el-input v-model="viewContent" type="textarea" rows="18" readonly/>
  </el-dialog>

  <!-- 编辑弹窗 -->
  <el-dialog v-model="editDialog" title="编辑剧本" width="70%">
    <el-form :model="editForm" label-width="80px">
      <el-form-item label="标题">
        <el-input v-model="editForm.title"/>
      </el-form-item>
      <el-form-item label="主题">
        <el-input v-model="editForm.topic"/>
      </el-form-item>
      <el-form-item label="风格">
        <el-select v-model="editForm.style">
          <el-option label="爽文" value="cool"/>
          <el-option label="甜宠" value="sweet"/>
          <el-option label="悬疑" value="mystery"/>
        </el-select>
      </el-form-item>
      <el-form-item label="集数">
        <el-input-number v-model="editForm.ep_count"/>
      </el-form-item>
      <el-form-item label="剧本内容">
        <el-input v-model="editForm.content" type="textarea" rows="16"/>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="editDialog=false">取消</el-button>
      <el-button type="primary" @click="submitEdit">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import {ref, onMounted} from "vue";
import request from "@/utils/request";
import {ElMessage, ElMessageBox} from "element-plus";
import {useRouter} from "vue-router";
const router = useRouter();

const tableData = ref<any[]>([])
const page = ref(1)
const size = ref(10)
const total = ref(0)

const viewDialog = ref(false)
const viewContent = ref("")

const editDialog = ref(false)
const editForm = ref({
  id:0, title:"", topic:"", style:"cool", ep_count:10, content:""
})

const mapStyle = (v:string)=>{
  const map:Record<string,string> = {cool:"爽文", sweet:"甜宠", mystery:"悬疑"}
  return map[v] || v
}

async function loadList(){
  const r = await request.get("/api/v1/script/list", {params:{page:page.value, size:size.value}})
  tableData.value = r.data.items
  total.value = r.data.total
}

function openView(row:any){
  viewContent.value = row.content
  viewDialog.value = true
}

function openEdit(row:any){
  editForm.value = {...row}
  editDialog.value = true
}

async function submitEdit(){
  await request.put(`/api/v1/script/${editForm.value.id}`, editForm.value)
  ElMessage.success("保存成功")
  editDialog.value = false
  loadList()
}

async function del(row:any){
  await ElMessageBox.confirm("确定删除这个剧本？删除不可恢复")
  await request.delete(`/api/v1/script/${row.id}`)
  ElMessage.success("删除成功")
  loadList()
}

async function importCanvas(row:any){
  await request.post(`/api/v1/script/${row.id}/import_canvas`)
  ElMessage.success("导入画布成功，可前往画布页面编辑")
}

onMounted(()=>loadList())
</script>

