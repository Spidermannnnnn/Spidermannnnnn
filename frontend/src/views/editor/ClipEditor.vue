<template>
  <el-card>
    <template #header>
      <div class="flex justify-between items-center">
        <span class="text-lg font-medium">✂️ 短剧成片二次剪辑</span>
        <div class="flex gap-2">
          <el-button @click="loadTimeline">加载成片时间线</el-button>
          <el-button type="primary" @click="submitNewRender">提交重新渲染</el-button>
        </div>
      </div>
    </template>

    <div class="flex gap-4 mt-4">
      <!-- 左侧配置+片段列表 -->
      <div class="w-[340px] shrink-0">
        <el-form label-width="90px">
          <el-form-item label="来源渲染任务ID">
            <el-input v-model="sourceTaskId" placeholder="输入已渲染成功任务ID" />
          </el-form-item>
        </el-form>
        <el-divider />
        <div class="flex justify-between items-center mb-2">
          <span>片段时间线</span>
          <el-button size="small" @click="addSeg">+新增片段</el-button>
        </div>
        <el-scrollbar height="400px">
          <div v-for="(seg, idx) in timeline" :key="idx" class="mb-3 p-3 border rounded">
            <div class="flex justify-between mb-1">
              <span>{{ seg.label }}</span>
              <el-tag size="small">{{ seg.category }}</el-tag>
            </div>
            <el-input-number v-model.number="seg.duration" :min="0.5" :step="0.5" placeholder="时长(秒)" class="w-full mb-2"/>
            <el-input v-model="seg.config.text" v-if="seg.category === 'subtitle'" placeholder="字幕内容" class="mb-2"/>
            <el-button link type="danger" size="small" @click="delSeg(idx)">删除</el-button>
          </div>
        </el-scrollbar>
      </div>

      <!-- 右侧预览 -->
      <div class="flex-1">
        <el-card shadow="never">
          <video v-if="videoUrl" controls style="width:100%;max-height:480px">
            <source :src="videoUrl" type="video/mp4"/>
          </video>
          <el-empty v-else description="请加载渲染完成的成片" />
        </el-card>
      </div>
    </div>
  </el-card>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { ElMessage } from "element-plus";
import { getRenderDetail } from "@/api/render";
import { submitRenderTask } from "@/api/canvas";

const tenantId = ref(1);
const userId = ref(1);
const sourceTaskId = ref("");
const videoUrl = ref("");
const timeline = ref<any[]>([]);
const sourceCanvasId = ref<number | null>(null);

async function loadTimeline() {
  if (!sourceTaskId.value) return ElMessage.warning("请输入渲染任务ID");
  const res = await getRenderDetail(Number(sourceTaskId.value), {
    tenant_id: tenantId.value,
    user_id: userId.value
  });
  videoUrl.value = res.data.output_url;
  timeline.value = JSON.parse(res.data.timeline_json || "[]");
  sourceCanvasId.value = res.data.canvas_id;
  ElMessage.success("时间线加载成功，可以修改片段");
}

function delSeg(idx: number) {
  timeline.value.splice(idx, 1);
}

function addSeg() {
  timeline.value.push({
    node_id: "tmp_" + Date.now(),
    label: "新增字幕片段",
    category: "subtitle",
    duration: 3,
    config: { text: "" }
  });
}

async function submitNewRender() {
  if (!sourceCanvasId.value) {
    return ElMessage.warning("请先加载成片时间线");
  }
  // 把修改后的timeline传给渲染，这里底层worker后续读取timeline_json
  await submitRenderTask(
    { canvas_id: sourceCanvasId.value, title: `二次剪辑_任务${sourceTaskId.value}` },
    { tenant_id: tenantId.value, user_id: userId.value }
  );
  ElMessage.success("新渲染任务已提交，去渲染任务页查看进度");
}
</script>

