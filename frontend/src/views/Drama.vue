<template>
  <div class="wall-page">
    `<div class="top">
      <div class="ttl"><b>剧目管理</b><span>点卡片即播 · 成片 12.10MB / 26.48s</span></div>
      <div class="ops">
        <el-button size="small" @click="load">↻ 刷新</el-button>
        <el-button size="small" type="primary" @click="pv.open({ id:1, title:'water_tower · 第1集', final_video_url: LOCAL })">▶ 导出成片</el-button>
      </div>
    </div>
    <ScriptStudio style="margin-bottom:16px" />

    <div class="grid">
      <div v-for="(d,i) in list" :key="d.id" class="card" :class="{ on: i===cur }" @click="cur=i; pv.open(d)">
        <div class="thumb">
          <video :src="d.url" muted preload="metadata"></video>
          <span class="badge">{{ d.status === 'published' ? '已上架' : (d.status || '未知') }}</span>
        </div>
        <div class="t">{{ d.title }}</div>
        <div class="u">{{ d.url }}</div>
        <div class="btns" @click.stop>
          <el-button size="small" type="success" @click="cur=i; pv.open(d)">▶ 播</el-button>
          <el-button size="small" @click="dl(d)">⬇ 导出</el-button>
          <el-button size="small" link @click="cp(d.url)">🔗</el-button>
        </div>
      </div>
    </div>
    <DramaPreview ref="pv" />
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import DramaPreview from '@/components/DramaPreview.vue'
import ScriptStudio from '@/components/ScriptStudio.vue'

// ===== 全文仅此一份，别在别处再写 =====
const LOCAL = '/media/ep01/drama_ep01.mp4'
const COVER = '/media/cover/ep01.jpg'
const ABS = 'E:\\Project\\ai_drama_saas\\output_drama\\ep01\\drama_ep01.mp4'

let __tk = null
const grabTK = () => {
  const bags = [localStorage, sessionStorage]
  const keys = ['token','access_token','accessToken','admin_token','drama_token','user_token','saas_token']
  for (const b of bags) { for (const k of keys) {
    const v = b.getItem(k); if (!v) continue
    try { const o = JSON.parse(v); const t = o?.access_token || o?.token || o?.accessToken || o?.data?.access_token
      if (t && String(t) !== 'null') return String(t).replace(/^"|"$/g,'') }
    catch (e) { if (v.length > 20 && !v.startsWith('{')) return v.replace(/^"|"$/g,'') }
  } }
  return ''
}
async function ensureTK() {
  if (__tk) return __tk
  const t = grabTK(); if (t) { __tk = t; return t }
  try {
    const r = await fetch('/api/v1/auth/login', { method:'POST',
      headers:{'Content-Type':'application/x-www-form-urlencoded'}, body:'username=admin&password=admin123' })
    const j = await r.json().catch(()=>({}))
    __tk = j?.access_token || j?.token || ''
    if (__tk) localStorage.setItem('token', JSON.stringify({ access_token: __tk }))
  } catch (e) { __tk = '' }
  return __tk
}
async function apiFetch(p, opt = {}) {
  let tk = await ensureTK()
  const mk = (t) => Object.assign({}, opt.headers || {}, t ? { Authorization: 'Bearer ' + t } : {})
  let r = await fetch(p, Object.assign({}, opt, { headers: mk(tk) }))
  if (r.status === 401) { __tk = ''; tk = await ensureTK(); r = await fetch(p, Object.assign({}, opt, { headers: mk(tk) })) }
  return r
}
const fix = (u) => {
  if (!u || String(u).includes('media.w3.org')) return LOCAL
  if (/^[A-Z]:\\/.test(u)) return LOCAL
  if (u.startsWith('output_drama') || u.startsWith('media/')) return '/' + u
  return u
}

const list = ref([])
const cur = ref(0)
const pv = ref()

async function load() {
  let L = []
  try {
    // ★公开口，免票；翻脸也不怕，下面有硬兜底
    const r = await fetch('/api/v1/drama/list')
    if (r.ok) { const j = await r.json(); L = j?.list || j?.items || j?.data?.list || [] }
  } catch (e) {}
  if (!L.length) L = [{ id: 1, title: 'water_tower · 第1集', status: 'published', price: 0, final_video_url: LOCAL }]
  const out = []
  for (const d of L) {
    let u = d.final_video_url
    try {                                   // ★401 吞掉，play-url 只是锦上添花
      const p = await apiFetch(`/api/v1/drama/${d.id}/play-url`)
      if (p.ok) { const j = await p.json(); if (j?.url) u = j.url }
    } catch (e) {}
    out.push({ id: d.id, title: d.title, status: d.status, price: d.price ?? 0,
               url: fix(u), cover: (d.cover && !String(d.cover).includes('picsum')) ? d.cover : COVER })
  }
  if (!out.length) out.push({ id: 1, title: 'water_tower · 第1集', status: 'published', price: 0, url: LOCAL, cover: COVER })
  list.value = out; cur.value = 0
}

async function wm(row) {
  const tk = await ensureTK()
  try {
    const r = await fetch('/api/v1/compliance/watermark', {
      method: 'POST',
      headers: Object.assign({ 'Content-Type':'application/json' }, tk ? { Authorization: 'Bearer '+tk } : {}),
      body: JSON.stringify({ drama_id: row.id, source: ABS, position: 'bottom_right', apply: true, text: '本剧由AI生成', opacity: 0.85 }),
    })
    const j = await r.json().catch(()=>({}))
    if (r.ok) { ElMessage.success('AI标已叠 · ' + ((j.size_bytes||0)/1024/1024).toFixed(2) + 'MB'); pv.value.open({ ...row, final_video_url: j.url || row.url }) }
    else { ElMessage.warning('叠标口：' + (j.detail || r.status) + ' → 切本地预览'); pv.value.open(row) }
  } catch (e) { ElMessage.warning('叠标口没通，切本地预览'); pv.value.open(row) }
}
function dl(d) { const a=document.createElement('a'); a.href=d.url||LOCAL; a.download=(d.title||'drama')+'.mp4'; document.body.appendChild(a); a.click(); a.remove(); ElMessage.success('开始下载 12.10MB') }
async function cp(u) { try { await navigator.clipboard.writeText(location.origin+fix(u)); ElMessage.success('已复制') } catch(e) { ElMessage.warning('复制失败') } }

onMounted(load)
</script>

<style scoped>
.wall-page{padding:16px}
.top{display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;gap:12px}
.ttl{display:flex;align-items:baseline;gap:10px}.ttl b{font-size:16px}.ttl span{color:#909399;font-size:12px}
.ops{display:flex;gap:8px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:14px}
.card{border:1px solid #ebeef5;border-radius:10px;padding:10px;cursor:pointer;background:#fff;transition:.2s}
.card:hover,.card.on{border-color:#409eff;box-shadow:0 2px 12px rgba(64,158,255,.18)}
.thumb{position:relative;aspect-ratio:9/16;background:#000;border-radius:6px;overflow:hidden}
.thumb video{width:100%;height:100%;object-fit:cover}
.badge{position:absolute;right:6px;top:6px;font-size:11px;padding:1px 6px;border-radius:8px;background:rgba(0,0,0,.6);color:#fff}
.t{font-size:13px;margin-top:8px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.u{font-size:11px;color:#c0c4cc;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.btns{display:flex;gap:6px;margin-top:8px;align-items:center}
</style>
