<template>
  <el-card>
    <template #header>
      <div class="flex justify-between">
        <span>渲染任务管理</span>
        <el-button @click="$router.push('/canvas')">返回镜头画布</el-button>
      </div>
    </template>
    <el-table :data="tableData" border stripe>
      <el-table-column prop="id" label="ID" width="70"/>
      <el-table-column prop="title" label="任务名称"/>
      <el-table-column label="状态" width="100">
        <template #default="scope">
          <el-tag :type="statusTag(scope.row.status)">
            {{ mapStatus(scope.row.status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="创建时间" width="180"/>
      <el-table-column label="成片" width="160">
        <template #default="scope">
          <el-button v-if="scope.row.video_url" size="small" type="success" @click="openVideo(scope.row.video_url)">预览/下载</el-button>
          <span v-else>-</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="260">
        <template #default="scope">
          <el-button size="small" @click="openLog(scope.row)">日志</el-button>
          <el-button size="small" type="warning" @click="cancelTask(scope.row)" v-if="['pending','running'].includes(scope.row.status)">取消</el-button>
          <el-button size="small" type="danger" @click="delTask(scope.row)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination v-model:current-page="page" v-model:page-size="size" :total="total" @change="loadList" style="margin-top:16px"/>
  </el-card>

  <!-- 日志弹窗 -->
  <el-dialog v-model="logDialog" title="渲染日志" width="70%">
    <el-input v-model="logText" type="textarea" rows="16" readonly/>
  </el-dialog>

  <!-- 视频预览弹窗 -->
  <el-dialog v-model="videoDialog" title="成片预览" width="80%">
    <video :src="videoSrc" controls style="width:100%;max-height:600px;"></video>
  </el-dialog>
</template>

<script setup lang="ts">
import {ref, onMounted} from "vue";
import request from "@/utils/request";
import {ElMessage, ElMessageBox} from "element-plus";
const tableData = ref<any[]>([])
const page = ref(1)
const size = ref(10)
const total = ref(0)

const logDialog = ref(false)
const logText = ref("")
const videoDialog = ref(false)
const videoSrc = ref("")

const mapStatus = (s:string)=>{
  const map:Record<string,string> = {pending:"排队中",running:"渲染中",done:"成功",failed:"失败",canceled:"已取消"}
  return map[s] || s
}
const statusTag = (s:string)=>{
  const map:Record<string,string> = {pending:"info",running:"warning",done:"success",failed:"danger",canceled:"info"}
  return map[s] || "info"
}

async function loadList(){
  const r = await request.get("/api/v1/render_task/list", {params:{page:page.value, size:size.value}})
  tableData.value = r.data.items
  total.value = r.data.total
}

function openLog(row:any){
  logText.value = row.log || "暂无日志"
  logDialog.value = true
}
function openVideo(url:string){
  videoSrc.value = url
  videoDialog.value = true
}
async function cancelTask(row:any){
  await ElMessageBox.confirm("确定取消渲染任务？")
  await request.post(`/api/v1/render_task/${row.id}/cancel`)
  ElMessage.success("任务已取消")
  loadList()
}
async function delTask(row:any){
  await ElMessageBox.confirm("删除任务不可恢复")
  await request.delete(`/api/v1/render_task/${row.id}`)
  ElMessage.success("删除成功")
  loadList()
}

onMounted(()=>loadList())
</script>

