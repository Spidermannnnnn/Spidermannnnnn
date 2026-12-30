// ★ 缺口8: 前端只认这一份契约, 别再轮询字面量 / 别再拿空 job_id 敲门(那张 state?job_id= 空等号灰卡)
// 后端: GET /api/v1/drama/generate/state?job_id=  → {job_id,stage,progress,steps:[{step,status,progress,err}],log[]}
//       POST /api/v1/drama/generate              → {job_id,episode,stage,reused}   (带 X-Idem-Key)
//       POST /api/v1/drama/job/{id}/rerun?step=concat
//       GET  /api/v1/drama/shots                 → {total,with_url,ready_chain,...}

const BASE = '/api/v1/drama'

export type Step = { step: string; status: string; progress: number; err: string | null }
export type JobState = {
  job_id: string
  episode: number
  stage: string
  progress: number
  err: string | null
  steps: Step[]
  log: string[]
  result?: Record<string, any>
}

async function j<T>(r: Response): Promise<T> {
  // ★ 不学后端把 500 洗成"登录失效": 状态码原样吼出来
  if (!r.ok) {
    let detail = ''
    try { detail = (await r.json()).detail || '' } catch { /* ignore */ }
    throw new Error(`HTTP ${r.status} ${detail}`.trim())
  }
  return r.json() as Promise<T>
}

export async function generate(episode: number, title: string, text = '凌晨一点，光谷。') {
  const idem = 'weld-' + (crypto.randomUUID?.() ?? Math.random().toString(16).slice(2))
  const r = await fetch(`${BASE}/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Idem-Key': idem },   // ★ 真幂等只认它
    body: JSON.stringify({ title, episode, shots: [{ role: 'narrator', text }] }),
  })
  return j<{ job_id: string; episode: number; stage: string; reused: boolean }>(r)
}

export async function state(jobId: string) {
  if (!jobId) throw new Error('job_id 空着就别敲 —— 那会把 13 点那具老尸端出来')
  const r = await fetch(`${BASE}/generate/state?job_id=${encodeURIComponent(jobId)}`)
  return j<JobState>(r)
}

export async function rerun(jobId: string, step = 'concat') {
  if (!jobId) throw new Error('job_id 空着别重跑')
  const r = await fetch(`${BASE}/job/${encodeURIComponent(jobId)}/rerun?step=${step}`, { method: 'POST' })
  return j<JobState>(r)
}

export async function shots(episode = 1, dramaId = 1) {
  const r = await fetch(`${BASE}/shots?episode=${episode}&drama_id=${dramaId}`)
  return j<{ total: number; with_url: number; ready_chain: number; artifact_rows: number }>(r)
}

export async function claim(episode = 1, dramaId = 1) {
  const r = await fetch(`${BASE}/shots/claim`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ episode, drama_id: dramaId }),
  })
  return j<{ ok: boolean; claimed: number; in_db: number; ep_dir: string }>(r)
}

export async function episodeVideo(ep: number) {
  const r = await fetch(`${BASE}/episode/${ep}/video`)
  return j<{ episode: number; job_id: string; url: string; duration: number; size: number }>(r)
}

/** ★ 轮询只认 steps, 不再读什么 set_stage 字面量; 崽掉了(网络错)当场停, 不刷屏 */
export function watch(
  jobId: string,
  onTick: (s: JobState) => void,
  intervalMs = 2000,
  maxTicks = 60,
): () => void {
  let timer: ReturnType<typeof setInterval> | null = null
  let n = 0
  const tick = async () => {
    n += 1
    try {
      const s = await state(jobId)
      onTick(s)
      if (s.stage === 'done' || s.stage === 'failed') stop()
    } catch (e) {
      onTick({ job_id: jobId, episode: 0, stage: 'lost', progress: 0, err: String(e), steps: [], log: [] })
      stop()
    }
    if (n >= maxTicks) stop()
  }
  function stop() { if (timer) { clearInterval(timer); timer = null } }
  timer = setInterval(tick, intervalMs)
  void tick()
  return stop
}

// ★ Production.vue 里就这么用(20 行接完, Vite 那十九条当场停):
//   import { generate, watch, claim } from '@/api/drama'
//   const { job_id } = await generate(1, '午夜食堂-ep1')
//   watch(job_id, s => {
//     progress.value = s.progress
//     stepText.value = s.steps.map(x => `${x.step}:${x.status}`).join(' → ')
//     if (s.stage === 'failed') ElMessage.error(s.err || '焊炸了')
//     if (s.stage === 'done')   videoSrc.value = s.result?.url   // ← /output_drama/ep1/xxx.mp4
//   })
