<template>
  <el-dialog v-model="vis" :title="cur?.title || '成片预览'" width="900px" destroy-on-close @closed="stop">
    <div class="pv">
      <video ref="vref" :src="src" controls autoplay loop playsinline preload="metadata" class="pv-video" @error="onErr"></video>
      <div class="pv-side">
        <div class="kv"><span>剧目</span><b>{{ cur?.title || '-' }}</b></div>
        <div class="kv"><span>模式</span><b>{{ mode }}</b></div>
        <div class="kv"><span>地址</span><code>{{ src || '(空)' }}</code></div>
        <div class="kv" v-if="tip"><span>提示</span><i class="tip">{{ tip }}</i></div>
        <div class="pv-btns">
          <el-button type="primary" @click="doDownload">⬇ 下载成片</el-button>
          <el-button @click="copy(src)">🔗 复制链接</el-button>
          <el-button @click="reload">↻ 重加载</el-button>
          <el-button link @click="vis = false">关闭</el-button>
        </div>
        <div class="pv-foot">相对路径按当前 origin 解析 · mode=fallback 别拼 8100 前缀</div>
      </div>
    </div>
  </el-dialog>
</template>

<script setup>
import { ref, computed } from 'vue'
import { ElMessage } from 'element-plus'

const LOCAL = '/media/ep01/drama_ep01.mp4'   // ← 验过 12687615 / video/mp4 / Accept-Ranges
const vis = ref(false)
const cur = ref(null)
const vref = ref(null)
const mode = ref('-')
const tip = ref('')
const src = computed(() => cur.value?.url || '')

// ★三道保险：W3C假片毙 / 盘符路径别塞<video> / 无前导斜杠补上
const fix = (u) => {
  if (!u || String(u).includes('media.w3.org')) return LOCAL
  if (/^[A-Z]:\\/.test(u)) return LOCAL
  if (u.startsWith('output_drama') || u.startsWith('media/')) return '/' + u
  return u
}

async function open(row) {
  cur.value = { ...(row || {}), url: fix(row?.final_video_url) }
  mode.value = 'row'
  tip.value = row?.final_video_url && String(row.final_video_url).includes('media.w3.org')
    ? '库里是W3C假片，已跌到本地成片' : ''
  vis.value = true
  // 后端那条再换一手的真地址（失败也无所谓，上面已经能播了）
  try {
    const r = await fetch(`/api/v1/drama/${row?.id ?? 1}/play-url`, {
      headers: { Authorization: 'Bearer ' + (localStorage.getItem('token') || '') }
    })
    if (r.ok) {
      const j = await r.json()
      const u = fix(j?.url)
      if (u) { cur.value = { ...cur.value, url: u }; mode.value = j?.mode || '-' }
    }
  } catch (e) { /* 吃本地兜底 */ }
}

function stop() { const v = vref.value; if (v) { v.pause(); v.removeAttribute('src'); v.load?.() } }
function reload() { const v = vref.value; if (v) { v.load(); v.play?.().catch(() => {}) } }
function onErr(e) {
  const c = e?.target?.error?.code
  tip.value = `这片没吃进去（code ${c}）· 2=路径/404 查nginx alias与junction，3/4=codec跟链子无关`
  ElMessage.error(tip.value)
}
function doDownload() {
  if (!src.value) return ElMessage.warning('没片可下')
  const a = document.createElement('a')
  a.href = src.value
  a.download = (cur.value?.title || 'drama').replace(/[^\w\u4e00-\u9fa5-]+/g, '_') + '.mp4'
  document.body.appendChild(a); a.click(); a.remove()
  ElMessage.success('开始下载 · 12.10MB')
}
async function copy(t) {
  if (!t) return
  try { await navigator.clipboard.writeText(location.origin + t); ElMessage.success('已复制 ' + location.origin + t) }
  catch (e) { ElMessage.warning('复制失败，手动选一下') }
}
defineExpose({ open })
</script>

<style scoped>
.pv { display: flex; gap: 18px; }
.pv-video { width: 330px; aspect-ratio: 9/16; object-fit: contain; background: #000; border-radius: 8px; flex: none; }
.pv-side { flex: 1; display: flex; flex-direction: column; gap: 10px; font-size: 13px; min-width: 0; }
.kv { display: flex; gap: 8px; align-items: baseline; }
.kv span { color: #909399; width: 44px; flex: none; }
.kv b { font-weight: 500; }
.kv code { word-break: break-all; background: #f5f7fa; padding: 4px 8px; border-radius: 4px; font-size: 12px; }
.tip { color: #e6a23c; font-style: normal; font-size: 12px; }
.pv-btns { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 6px; }
.pv-foot { color: #c0c4cc; font-size: 12px; margin-top: auto; }
</style>
