<template>
  <div style="font:14px/1.7 system-ui;max-width:880px;margin:40px auto;padding:0 20px">
    <h2>🎬 AIDrama 合规中台 · P0 控制台</h2>
    <div>端口 <b>8100</b>（唯一活口） · 生产侧 <code>/api/v1/pipeline/generate</code></div>
    <hr/>
    <button @click="login">① login</button>
    <button @click="gen" :disabled="!tk">② 出一条占位片</button>
    <button @click="poll" :disabled="!jid">③ 轮询</button>
    <span style="margin-left:12px">{{ msg }}</span>
    <pre style="background:#0f1120;color:#9fe6c8;padding:12px;border-radius:8px;min-height:120px">{{ out }}</pre>
    <div v-if="url"><video :src="url" controls width="520"></video></div>
  </div>
</template>
<script setup>
import { ref } from 'vue'
const tk = ref(''), jid = ref(''), msg = ref(''), out = ref(''), url = ref('')
const H = (t) => (t.value ? { Authorization: 'Bearer ' + t.value } : {})
async function login () {
  const r = await fetch('/api/v1/auth/login', { method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: 'username=admin&password=admin123' })
  const d = await r.json(); tk.value = d.access_token || ''
  msg.value = tk.value ? 'token ' + tk.value.slice(0, 12) + '…' : 'login炸:' + JSON.stringify(d).slice(0, 120)
}
async function gen () {
  const r = await fetch('/api/v1/pipeline/generate', { method: 'POST',
    headers: Object.assign({ 'Content-Type': 'application/json' }, H(tk)),
    body: JSON.stringify({ title: '午夜食堂', episode: 1, shots: [
      { role: 'narrator', text: '凌晨一点，光谷。' },
      { role: 'boss', text: '坐吧，锅还开着。' },
      { role: 'girl', text: '第七版了，你们几点打烊？' }] }) })
  const d = await r.json(); jid.value = d.job_id; out.value = JSON.stringify(d, null, 1)
}
async function poll () {
  for (let i = 0; i < 25; i++) {
    await new Promise(r => setTimeout(r, 2000))
    const d = await (await fetch('/api/v1/pipeline/state?job_id=' + jid.value, { headers: H(tk) })).json()
    out.value = JSON.stringify(d, null, 1); msg.value = i * 2 + 's stage=' + d.stage + ' ' + d.progress + '%'
    if (d.stage === 'done') { url.value = (d.result && d.result.url) || ''; break }
    if (d.stage === 'failed') { msg.value = 'ERR ' + d.err; break }
  }
}
</script>