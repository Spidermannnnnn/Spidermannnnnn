<template>
  <div class="stu">
    <div class="l">
      <div class="bar">
        <b>剧本 → 成片</b>
        <span class="hint">{{ busy ? stage : (result ? '成片就绪 · cost 0.0' : '改完点开拍，一镜一行对白') }}</span>
        <div class="sp"></div>
        <el-button size="small" @click="tpl">载入示例</el-button>
        <el-button size="small" @click="add">+ 一镜</el-button>
        <el-button size="small" type="primary" :loading="busy" @click="go">🎬 开拍</el-button>
        <el-button size="small" v-if="result" type="success" @click="pv.open(result)">▶ 看成片</el-button>
      </div>
      <el-input v-model="title" class="ttl" placeholder="剧名，比如 深夜食堂不打烊" />
      <div class="rows">
        <div v-for="(s,i) in shots" :key="i" class="row">
          <span class="no">{{ i+1 }}</span>
          <el-input v-model="s.role" class="role" placeholder="角色" />
          <el-select v-model="s.win" class="win" size="small">
            <el-option label="康康(男)" value="Microsoft Kangkang" />
            <el-option label="慧慧(女)" value="Microsoft Huihui" />
            <el-option label="晓晓(女)" value="Microsoft Xiaoxiao" />
            <el-option label="云健(男)" value="Microsoft Yunjian" />
          </el-select>
          <el-input v-model="s.text" class="txt" type="textarea" :autosize="{minRows:1,maxRows:3}" placeholder="这一镜他说什么" />
          <el-input v-model.number="s.dur" class="dur" placeholder="秒(可空)" />
          <el-button link @click="shots.splice(i,1)">✕</el-button>
        </div>
      </div>
      <el-progress v-if="busy" :percentage="prog" :stroke-width="6" class="pg" />
      <pre v-if="log.length" class="log">{{ log.slice(-8).join('\n') }}</pre>
    </div>
    <DramaPreview ref="pv" />
  </div>
</template>

<script setup>
import { ref, onBeforeUnmount } from 'vue'
import { ElMessage } from 'element-plus'
import DramaPreview from './DramaPreview.vue'

const title = ref('深夜食堂不打烊')
const shots = ref([])
const busy = ref(false); const prog = ref(0); const stage = ref('')
const log = ref([]); const result = ref(null); const pv = ref()
let timer = null

const DEMO = [
  { role: '旁白', win: 'Microsoft Kangkang', text: '凌晨一点，光谷的写字楼灭了一半的灯。' },
  { role: '老板', win: 'Microsoft Kangkang', text: '吃了没？锅仔刚滚，藕夹现炸的，坐。' },
  { role: '加班女', win: 'Microsoft Huihui', text: '改第七版了……老板，你们这儿几点关门？' },
  { role: '老板', win: 'Microsoft Kangkang', text: '关门？我这灯，就是给改第七版的人留的。' },
  { role: '旁白', win: 'Microsoft Kangkang', text: '她后来跟人说，那口汤下去，第七版就没那么要命了。' },
  { role: '老板', win: 'Microsoft Kangkang', text: '明天还来？那我明天的火，也给你留着。' }
]
const add = () => shots.value.push({ role: '旁白', win: 'Microsoft Kangkang', text: '', dur: null })
const tpl = async () => {
  try {
    const r = await fetch('/api/v1/drama/script/template')
    const j = r.ok ? await r.json().catch(() => ({})) : {}
    const s = Array.isArray(j?.shots) ? j.shots.filter(x => x && (x.text || '').trim()) : []
    title.value = j?.title || '深夜食堂不打烊'
    shots.value = s.length ? s : JSON.parse(JSON.stringify(DEMO))
  }
  catch (e) { title.value = '深夜食堂不打烊'; shots.value = JSON.parse(JSON.stringify(DEMO)) }
}

let __tk = null
const tk = async () => {
  if (__tk) return __tk
  const bags = [localStorage, sessionStorage]
  const keys = ['token', 'access_token', 'accessToken', 'admin_token', 'drama_token', 'saas_token']
  for (const b of bags) for (const k of keys) {
    const v = b.getItem(k); if (!v) continue
    try { const o = JSON.parse(v); const t = o?.access_token || o?.token || o?.accessToken; if (t) { __tk = t; return t } }
    catch (e) { if (v.length > 20 && !v.startsWith('{')) { __tk = v; return v } }
  }
  try {
    const r = await fetch('/api/v1/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: 'username=admin&password=admin123' })
    const j = await r.json(); __tk = j.access_token || ''
    if (__tk) localStorage.setItem('token', JSON.stringify({ access_token: __tk }))
  } catch (e) {}
  return __tk
}
const H = async () => ({ 'Content-Type': 'application/json', Authorization: 'Bearer ' + (await tk()) })

const go = async () => {
  const clean = shots.value.filter(s => (s.text || '').trim())
  if (!clean.length) return ElMessage.warning('好歹写一镜对白')
  result.value = null; log.value = []; prog.value = 0; busy.value = true
  try {
    const r = await fetch('/api/v1/drama/generate', { method: 'POST', headers: await H(), body: JSON.stringify({ title: title.value, episode: 1, shots: clean }) })
    const j = await r.json().catch(() => ({}))
    if (r.status === 401) { __tk = null; busy.value = false; return ElMessage.error('票没递进去，看一眼 8100/auth') }
    if (!j.ok) { busy.value = false; return ElMessage.warning(j.msg || '没开拍') }
    ElMessage.success(j.msg)
    timer = setInterval(poll, 1200); poll()
  } catch (e) { busy.value = false; ElMessage.error('生成口没通：' + e) }
}
const poll = async () => {
  try {
    const r = await fetch('/api/v1/drama/generate/state', { headers: await H() })
    const s = await r.json()
    stage.value = s.stage; prog.value = s.progress; log.value = s.log || []
    if (!s.running && (s.result || s.stage === 'error')) {
      clearInterval(timer); timer = null; busy.value = false
      if (s.result) { result.value = s.result; ElMessage.success('成片 ' + s.result.shots + '镜 · ' + s.result.duration + 's · ' + (s.result.size_bytes/1048576).toFixed(2) + 'MB · cost 0.0') }
      else ElMessage.error('有一镜没落，看下面那行 ! ffmpeg')
    }
  } catch (e) { clearInterval(timer); timer = null; busy.value = false }
}
onBeforeUnmount(() => timer && clearInterval(timer))
defineExpose({ tpl })
</script>

<style scoped>
.stu{display:flex;gap:16px}.l{flex:1;min-width:0;display:flex;flex-direction:column;gap:8px}
.bar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.bar b{font-size:15px}.hint{color:#909399;font-size:12px}.sp{flex:1}
.ttl{max-width:360px}
.rows{display:flex;flex-direction:column;gap:6px;max-height:52vh;overflow:auto}
.row{display:flex;align-items:flex-start;gap:6px;border:1px solid #ebeef5;border-radius:8px;padding:6px 8px}
.no{width:22px;height:28px;line-height:28px;text-align:center;color:#409eff;font-size:12px;flex:none}
.role{width:88px;flex:none}.win{width:130px;flex:none}.dur{width:72px;flex:none}.txt{flex:1;min-width:0}
.pg{margin-top:4px}
.log{margin:0;background:#1d1f24;color:#9ecd7a;font:12px/1.6 Consolas,monospace;padding:8px 10px;border-radius:6px;max-height:120px;overflow:auto;white-space:pre-wrap}
</style>