<template>
  <div class="prod-page">
    <el-card shadow="never" class="prod-head">
      <div class="head-row">
        <el-space wrap>
          <span class="label">剧目</span>
          <el-select v-model="dramaId" style="width: 260px" @change="reloadAll">
            <el-option v-for="d in dramas" :key="d.id" :label="`#${d.id} ${d.title}`" :value="d.id" />
          </el-select>
          <el-tag v-for="(v, k) in providers.health" :key="k"
                  :type="v.available ? 'success' : 'info'" effect="plain">
            {{ k }}{{ v.available ? ' 可用' : ' 不可用' }}
          </el-tag>
          <el-tag v-for="(v, k) in providers.tts || {}" :key="'tts-' + k"
                  :type="v.available ? 'success' : 'info'" effect="plain">
            TTS·{{ k }}{{ v.available ? ' 可用' : ' 不可用' }}
          </el-tag>
        </el-space>
        <el-space>
          <span class="hint">样片 {{ providers.cost?.draft_per_min }} 分钟/分 · 成片 {{ providers.cost?.final_per_min }} 分钟/分</span>
          <el-button type="primary" :loading="reviewing" @click="submitReview">发布预审</el-button>
        </el-space>
      </div>
    </el-card>

    <el-tabs v-model="tab" class="prod-tabs">
      <el-tab-pane label="资产库" name="asset">
        <div class="toolbar">
          <el-space>
            <el-button type="primary" @click="openAsset()">新建资产</el-button>
            <el-select v-model="assetKind" clearable placeholder="全部类型" style="width: 140px" @change="loadAssets">
              <el-option label="角色" value="character" />
              <el-option label="场景" value="scene" />
              <el-option label="道具" value="prop" />
              <el-option label="服装" value="costume" />
              <el-option label="音色" value="voice" />
            </el-select>
            <el-switch v-model="crossOnly" active-text="仅可跨剧目复用" @change="loadAssets" />
            <el-button @click="openCompare">素材比对</el-button>
          </el-space>
          <span class="hint">分镜按 id 引用资产 → 这是跨集角色一致性的唯一做法</span>
        </div>
        <el-table :data="assets" border stripe v-loading="loadingAssets">
          <el-table-column prop="id" label="ID" width="70" />
          <el-table-column prop="kind" label="类型" width="90">
            <template #default="s"><el-tag effect="plain">{{ kindText(s.row.kind) }}</el-tag></template>
          </el-table-column>
          <el-table-column prop="name" label="名称" width="140" />
          <el-table-column prop="description" label="描述" show-overflow-tooltip />
          <el-table-column label="参考图" width="90">
            <template #default="s">{{ (s.row.ref_images || []).length }}</template>
          </el-table-column>
          <el-table-column label="三视图" width="80">
            <template #default="s">{{ viewCount(s.row) }}</template>
          </el-table-column>
          <el-table-column label="一致性种子" width="120">
            <template #default="s">
              <el-tag v-if="s.row.seed" size="small" effect="plain">{{ s.row.seed }}</el-tag>
              <span v-else class="hint">随机</span>
            </template>
          </el-table-column>
          <el-table-column label="共享" width="80">
            <template #default="s">
              <el-tag v-if="s.row.shared" size="small" type="success" effect="plain">团队</el-tag>
              <span v-else class="hint">私有</span>
            </template>
          </el-table-column>
          <el-table-column label="归属剧目" width="100">
            <template #default="s">
              <el-tag v-if="s.row.drama_id === dramaId" size="small" effect="plain">本剧</el-tag>
              <el-tag v-else size="small" type="info" effect="plain">他剧 #{{ s.row.drama_id }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="跨剧目复用" width="110">
            <template #default="s">
              <el-tag v-if="s.row.cross_drama" size="small" type="warning" effect="plain">可复用</el-tag>
              <span v-else class="hint">仅本剧</span>
            </template>
          </el-table-column>
          <el-table-column prop="voice_id" label="音色" width="180" />
          <el-table-column prop="status" label="状态" width="100">
            <template #default="s"><el-tag :type="s.row.status === 'ready' ? 'success' : 'info'">{{ s.row.status }}</el-tag></template>
          </el-table-column>
          <el-table-column label="操作" width="130">
            <template #default="s">
              <el-button size="small" @click="openAsset(s.row)">编辑</el-button>
              <el-button size="small" type="danger" plain @click="archiveAsset(s.row)">归档</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="分镜" name="shot">
        <div class="toolbar">
          <el-space>
            <el-button type="primary" @click="openShot()">新增镜头</el-button>
            <el-button @click="openQuote">整剧报价</el-button>
            <el-button @click="openPricing">单价设置</el-button>
            <el-button @click="loadShots">刷新</el-button>
            <el-tag effect="plain">共 {{ summary.count }} 镜 · 预估 {{ summary.total_duration }} 秒</el-tag>
          </el-space>
          <span class="hint">单镜头上限 {{ providers.cost?.max_duration || 30 }} 秒；改一条只重跑一条</span>
        </div>
        <el-table :data="shots" border stripe v-loading="loadingShots">
          <el-table-column label="镜头" width="90">
            <template #default="s">E{{ s.row.episode }} #{{ s.row.seq }}</template>
          </el-table-column>
          <el-table-column prop="title" label="标题" width="120" />
          <el-table-column prop="prompt" label="提示词" show-overflow-tooltip />
          <el-table-column prop="dialogue" label="台词" show-overflow-tooltip />
          <el-table-column prop="duration_sec" label="时长" width="80" />
          <el-table-column prop="quality" label="档位" width="80">
            <template #default="s"><el-tag effect="plain">{{ s.row.quality === 'final' ? '成片' : '样片' }}</el-tag></template>
          </el-table-column>
          <el-table-column prop="status" label="状态" width="110">
            <template #default="s"><el-tag :type="shotTag(s.row.status)">{{ s.row.status }}</el-tag></template>
          </el-table-column>
          <el-table-column label="通道" width="120">
            <template #default="s">
              <el-tag v-if="s.row.provider === 'mock'" type="warning" effect="plain">本地样片·兜底</el-tag>
              <el-tag v-else-if="s.row.provider === 'local'" type="info" effect="plain">本地 MuseTalk</el-tag>
              <el-tag v-else-if="s.row.provider === 'api'" type="success" effect="plain">云端模型</el-tag>
              <span v-else class="hint">自动</span>
            </template>
          </el-table-column>
          <el-table-column prop="version" label="版本" width="70" />
          <el-table-column label="操作" width="330">
            <template #default="s">
              <el-button size="small" :disabled="busy(s.row)" @click="render(s.row, 'draft')">出样片</el-button>
              <el-button size="small" type="primary" :disabled="busy(s.row)" @click="render(s.row, 'final')">出成片</el-button>
              <el-button size="small" :disabled="busy(s.row) || !s.row.output_url" @click="rerender(s.row)">重拍</el-button>
              <el-button v-if="s.row.output_url" size="small" link tag="a" :href="s.row.output_url" target="_blank">看片</el-button>
              <el-button size="small" type="danger" plain :disabled="busy(s.row)" @click="delShot(s.row)">删</el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-if="!loadingShots && shots.length === 0" description="还没有分镜，先新增一条" />
      </el-tab-pane>

      <el-tab-pane label="多轨时间轴" name="timeline">
        <div class="toolbar">
          <el-space wrap>
            <span class="label">集</span>
            <el-input-number v-model="tlEpisode" :min="1" size="small" style="width: 100px" @change="loadTimeline" />
            <el-tag effect="plain">总时长 {{ tl.tracks?.total ?? 0 }} 秒 · {{ tl.tracks?.clips?.length ?? 0 }} 镜</el-tag>
            <el-tag :type="tlTag(tl.status)">{{ tl.status || 'draft' }}</el-tag>
            <el-button size="small" @click="loadTimeline">刷新</el-button>
          </el-space>
          <el-space>
            <el-button size="small" :loading="savingTl" @click="saveTimeline">保存配置</el-button>
            <el-button size="small" type="primary" :loading="exportingTl" :disabled="tl.status === 'queued' || tl.status === 'exporting'" @click="doExport">导出成片</el-button>
            <el-button v-if="tl.output_url" size="small" link tag="a" :href="tl.output_url" target="_blank">看片</el-button>
          </el-space>
        </div>
        <el-alert v-if="tl.status === 'failed' && tl.error" type="error" :closable="false" :title="tl.error" class="tl-err" />

        <el-card shadow="never" class="tl-tracks">
          <div class="tl-row">
            <span class="tl-key">视频轨</span>
            <div class="tl-lane">
              <div v-for="c in tl.tracks?.clips || []" :key="c.shot_id" class="tl-clip"
                   :style="{ width: pct(c.duration) }"
                   :title="`E${c.episode} #${c.seq} ${c.text || ''}`">
                <span v-if="c.thumb" class="tl-thumb-dot" :class="{ ready: c.status === 'ready' || c.status === 'approved' }" />
                <span class="tl-clip-txt">E{{ c.episode }} #{{ c.seq }}</span>
                <span class="tl-clip-dur">{{ c.duration }}s</span>
              </div>
            </div>
          </div>
          <div class="tl-row">
            <span class="tl-key">字幕轨</span>
            <div class="tl-lane tl-lane-sub">
              <div v-for="(s, i) in tl.tracks?.subtitles || []" :key="i" class="tl-sub"
                   :style="{ width: pct(s.end - s.start) }" :title="s.text">{{ s.text }}</div>
              <span v-if="!(tl.tracks?.subtitles || []).length" class="hint">没有台词，字幕轨为空（可在分镜里填台词）</span>
            </div>
          </div>
          <div class="tl-row">
            <span class="tl-key">配乐轨</span>
            <div class="tl-lane tl-lane-audio">
              <span v-if="tl.tracks?.audio?.bgm" class="tl-bgm">
                {{ shortUrl(tl.tracks.audio.bgm) }} · 音量 {{ tl.tracks.audio.volume }}
              </span>
              <span v-else class="hint">未选配乐，导出时只保留原声音轨</span>
            </div>
          </div>
        </el-card>

        <el-card shadow="never" class="tl-config">
          <el-form :model="tl.config" label-width="96px" size="small">
            <el-row :gutter="12">
              <el-col :span="8">
                <el-form-item label="转场">
                  <el-select v-model="tl.config.transition.type" style="width: 100%">
                    <el-option label="淡入淡出 fade" value="fade" />
                    <el-option label="叠化 dissolve" value="dissolve" />
                    <el-option label="左滑 slideleft" value="slideleft" />
                    <el-option label="上滑 slideup" value="slideup" />
                  </el-select>
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="转场时长">
                  <el-input-number v-model="tl.config.transition.duration" :min="0" :max="2" :step="0.1" style="width: 100%" />
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="成片规格">
                  <el-select v-model="tl.config.size" style="width: 100%">
                    <el-option label="1080×1920 竖屏" value="1080x1920" />
                    <el-option label="720×1280 竖屏" value="720x1280" />
                    <el-option label="1920×1080 横屏" value="1920x1080" />
                  </el-select>
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="字幕"><el-switch v-model="tl.config.subtitle.enabled" /></el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="字幕字号">
                  <el-input-number v-model="tl.config.subtitle.font_size" :min="16" :max="64" style="width: 100%" />
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="字幕位置">
                  <el-input-number v-model="tl.config.subtitle.margin_v" :min="20" :max="400" :step="10" style="width: 100%" />
                </el-form-item>
              </el-col>
              <el-col :span="16">
                <el-form-item label="配乐地址">
                  <el-input v-model="tl.config.bgm.url" placeholder="素材库地址或 http 链接，留空即为无配乐" />
                </el-form-item>
              </el-col>
              <el-col :span="8">
                <el-form-item label="配乐音量">
                  <el-input-number v-model="tl.config.bgm.volume" :min="0" :max="1" :step="0.05" style="width: 100%" />
                </el-form-item>
              </el-col>
            </el-row>
            <el-divider content-position="left">音频轨（BGM / 音效）</el-divider>
            <div v-for="(tr, i) in tl.config.audio_tracks" :key="i" class="audio-track">
              <el-row :gutter="8" align="middle">
                <el-col :span="5">
                  <el-select v-model="tr.type" style="width: 100%">
                    <el-option label="配乐 BGM" value="bgm" />
                    <el-option label="音效 SFX" value="sfx" />
                  </el-select>
                </el-col>
                <el-col :span="9">
                  <el-input v-model="tr.url" placeholder="素材库地址或 http 链接" />
                </el-col>
                <el-col :span="3">
                  <el-input-number v-model="tr.volume" :min="0" :max="1" :step="0.05" controls-position="right" style="width: 100%" />
                </el-col>
                <el-col :span="3">
                  <el-input-number v-model="tr.start" :min="0" :step="0.5" controls-position="right" style="width: 100%" placeholder="起" />
                </el-col>
                <el-col :span="3">
                  <el-input-number v-model="tr.end" :min="0" :step="0.5" controls-position="right" style="width: 100%" placeholder="止" />
                </el-col>
                <el-col :span="1">
                  <el-button type="danger" link :icon="Delete" @click="removeTrack(i)" />
                </el-col>
              </el-row>
              <el-row :gutter="8" align="middle" class="audio-track-sub">
                <el-col :span="4">
                  <span class="hint">淡入 {{ tr.fade_in }}s / 淡出 {{ tr.fade_out }}s</span>
                </el-col>
                <el-col :span="4">
                  <el-input-number v-model="tr.fade_in" :min="0" :step="0.2" controls-position="right" style="width: 100%" />
                </el-col>
                <el-col :span="4">
                  <el-input-number v-model="tr.fade_out" :min="0" :step="0.2" controls-position="right" style="width: 100%" />
                </el-col>
                <el-col :span="4">
                  <el-switch v-model="tr.loop" active-text="循环铺满" inactive-text="单次" />
                </el-col>
              </el-row>
            </div>
            <el-button size="small" type="primary" plain :icon="Plus" @click="addTrack">新增音频轨</el-button>
          </el-form>
          <div class="hint">导出按成片分钟计费 {{ providers.cost?.draft_per_min ?? '' }} 档：转场、字幕烧制、配乐混音都在站内完成，不再走外部工具。</div>
        </el-card>
      </el-tab-pane>
    </el-tabs>

    <el-dialog v-model="assetVisible" :title="assetForm.id ? '编辑资产' : '新建资产'" width="620px">
      <el-form :model="assetForm" label-width="90px">
        <el-form-item label="类型">
          <el-select v-model="assetForm.kind" :disabled="!!assetForm.id" style="width: 100%">
            <el-option label="角色" value="character" />
            <el-option label="场景" value="scene" />
            <el-option label="道具" value="prop" />
            <el-option label="服装" value="costume" />
            <el-option label="音色" value="voice" />
          </el-select>
        </el-form-item>
        <el-form-item label="名称"><el-input v-model="assetForm.name" /></el-form-item>
        <el-form-item label="描述">
          <el-input v-model="assetForm.description" type="textarea" :rows="3"
                    placeholder="外形、服装、气质，会被拼进生成提示词" />
        </el-form-item>
        <el-form-item label="参考图">
          <el-input v-model="refText" type="textarea" :rows="2" placeholder="每行一个 URL，扁平兜底参考图（三视图未填时取用）" />
        </el-form-item>
        <el-form-item label="三视图">
          <el-row :gutter="8">
            <el-col :span="8">
              <div class="view-cell">
                <el-input v-model="assetForm.views.front" placeholder="正面 URL" />
                <img v-if="assetForm.views.front" :src="assetForm.views.front" class="thumb" />
                <el-upload action="" :http-request="(o:any)=>uploadView(o,'front')" :show-file-list="false">
                  <el-button size="small">上传</el-button>
                </el-upload>
              </div>
            </el-col>
            <el-col :span="8">
              <div class="view-cell">
                <el-input v-model="assetForm.views.side" placeholder="侧面 URL" />
                <img v-if="assetForm.views.side" :src="assetForm.views.side" class="thumb" />
                <el-upload action="" :http-request="(o:any)=>uploadView(o,'side')" :show-file-list="false">
                  <el-button size="small">上传</el-button>
                </el-upload>
              </div>
            </el-col>
            <el-col :span="8">
              <div class="view-cell">
                <el-input v-model="assetForm.views.back" placeholder="背面 URL" />
                <img v-if="assetForm.views.back" :src="assetForm.views.back" class="thumb" />
                <el-upload action="" :http-request="(o:any)=>uploadView(o,'back')" :show-file-list="false">
                  <el-button size="small">上传</el-button>
                </el-upload>
              </div>
            </el-col>
          </el-row>
        </el-form-item>
        <el-form-item label="表情变体">
          <div class="expr-list">
            <div v-for="(e, i) in exprList" :key="i" class="expr-row">
              <el-input v-model="e.name" placeholder="表情名（如：开心）" style="width: 130px" />
              <el-input v-model="e.url" placeholder="参考图 URL" />
              <el-upload action="" :http-request="(o:any)=>uploadExpr(o,i)" :show-file-list="false">
                <el-button size="small">上传</el-button>
              </el-upload>
              <img v-if="e.url" :src="e.url" class="thumb" />
              <el-button size="small" type="danger" plain :icon="Delete" @click="exprList.splice(i,1)" />
            </div>
            <el-button size="small" :icon="Plus" @click="exprList.push({ name: '', url: '' })">添加表情</el-button>
          </div>
        </el-form-item>
        <el-form-item label="一致性种子">
          <el-input v-model="assetForm.seed" placeholder="同角色跨镜头复用同一 seed，降低换脸漂移；留空随机" />
        </el-form-item>
        <el-form-item label="跨集复用">
          <el-switch v-model="assetForm.cross_drama" active-text="允许跨集/跨剧目复用" inactive-text="仅当前剧目" />
        </el-form-item>
        <el-form-item label="团队共享">
          <el-switch v-model="assetForm.shared" active-text="同租户成员素材库可见" inactive-text="仅自己可见" />
        </el-form-item>
        <el-form-item label="音色">
          <el-select v-model="assetForm.voice_id" clearable style="width: 100%"
                     placeholder="留空跟随默认音色">
            <el-option v-for="v in voices" :key="v.voice_id" :label="v.name" :value="v.voice_id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="assetVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveAsset">保存</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="shotVisible" title="新增镜头" width="680px">
      <el-form :model="shotForm" label-width="90px">
        <el-form-item label="集/序号">
          <el-input-number v-model="shotForm.episode" :min="1" />
          <span class="gap" />
          <el-input-number v-model="shotForm.seq" :min="1" placeholder="留空自动" />
        </el-form-item>
        <el-form-item label="标题"><el-input v-model="shotForm.title" /></el-form-item>
        <el-form-item label="提示词">
          <el-input v-model="shotForm.prompt" type="textarea" :rows="4"
                    placeholder="主体 + 动作 + 运镜 + 光线；角色描述会自动拼接" />
        </el-form-item>
        <el-form-item label="时长/画幅">
          <el-input-number v-model="shotForm.duration_sec" :min="1" :max="30" />
          <span class="gap" />
          <el-select v-model="shotForm.aspect" style="width: 110px">
            <el-option label="9:16" value="9:16" /><el-option label="16:9" value="16:9" />
            <el-option label="1:1" value="1:1" /><el-option label="4:5" value="4:5" />
          </el-select>
        </el-form-item>
        <el-form-item label="出场角色">
          <el-select v-model="shotForm.character_ids" multiple style="width: 100%" placeholder="从资产库选角色">
            <el-option v-for="a in characters" :key="a.id" :label="a.name" :value="a.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="场景">
          <el-select v-model="shotForm.scene_id" clearable style="width: 100%">
            <el-option v-for="a in scenes" :key="a.id" :label="a.name" :value="a.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="台词">
          <el-input v-model="shotForm.dialogue" type="textarea" :rows="2"
                    placeholder="本地数字人会用它配音，同时作为字幕文本；留空则用提示词兜底" />
        </el-form-item>
        <el-form-item label="音色">
          <el-select v-model="shotForm.voice_id" clearable style="width: 100%"
                     placeholder="留空跟随角色资产音色">
            <el-option v-for="v in voices" :key="v.voice_id" :label="v.name" :value="v.voice_id" />
          </el-select>
        </el-form-item>
        <el-form-item label="灯光预设">
          <el-row :gutter="8">
            <el-col :span="9"><el-input v-model="shotForm.lighting.preset" placeholder="预设名，如 电影感夜景" /></el-col>
            <el-col :span="7"><el-input v-model="shotForm.lighting.key" placeholder="主光位" /></el-col>
            <el-col :span="8"><el-input v-model="shotForm.lighting.rim" placeholder="轮廓光" /></el-col>
          </el-row>
        </el-form-item>
        <el-form-item label="多角度候选">
          <div class="grid-block">
            <el-select v-model="shotForm.shot_grid.layout" size="small" style="width: 120px">
              <el-option label="宫格 9" value="9" />
              <el-option label="宫格 25" value="25" />
            </el-select>
            <div v-for="(o, i) in shotForm.shot_grid.options" :key="i" class="expr-row">
              <el-input v-model="o.angle" placeholder="角度，如：正面/俯拍" size="small" style="width: 130px" />
              <el-input v-model="o.prompt" placeholder="该角度提示词" size="small" />
              <el-input v-model="o.ref_url" placeholder="参考图 URL" size="small" />
              <el-button size="small" type="danger" plain :icon="Delete" @click="shotForm.shot_grid.options.splice(i, 1)" />
            </div>
            <el-button size="small" :icon="Plus" @click="shotForm.shot_grid.options.push({ angle: '', prompt: '', ref_url: '' })">添加候选角度</el-button>
          </div>
        </el-form-item>
        <el-form-item label="复刻来源">
          <el-input v-model="shotForm.replay_url" placeholder="参考爆款视频 URL，解析镜头语言后复刻；留空则非复刻" />
        </el-form-item>
        <el-form-item label="Provider">
          <el-radio-group v-model="shotForm.provider">
            <el-radio value="auto">自动</el-radio>
            <el-radio value="mock">本地样片</el-radio>
            <el-radio value="api">外部模型</el-radio>
            <el-radio value="local">本地 MuseTalk</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="模型">
          <el-select v-model="shotForm.model_id" clearable placeholder="跟随 Provider 自动选择" style="width: 100%">
            <el-option v-for="m in models" :key="m.model_id" :value="m.model_id"
                       :label="`${m.label}（${m.vendor}）·≈${m.est_seconds}s`" :disabled="!m.available" />
          </el-select>
          <el-table :data="estimates" size="small" border stripe style="width: 100%; margin-top: 8px" max-height="220">
            <el-table-column label="模型" min-width="180">
              <template #default="s">
                <div>{{ s.row.label }}</div>
                <div class="hint">{{ s.row.vendor }}</div>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="s">
                <el-tag :type="s.row.available ? 'success' : 'info'" size="small">
                  {{ s.row.available ? '可用' : '不可用' }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="计量" width="100">
              <template #default="s">{{ s.row.meter === 'cloud-seconds' ? '云端秒' : '渲染分钟' }}</template>
            </el-table-column>
            <el-table-column label="预估金额" width="100">
              <template #default="s">{{ s.row.charge }}</template>
            </el-table-column>
            <el-table-column label="预计耗时" width="100">
              <template #default="s">≈{{ s.row.est_seconds }}s</template>
            </el-table-column>
          </el-table>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="shotVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveShot">创建</el-button>
      </template>
    </el-dialog>

    <!-- 出片单价设置 -->
    <el-dialog v-model="pricingVisible" title="出片单价设置" width="520px">
      <el-form label-width="150px">
        <el-form-item label="样片单价（/分钟）">
          <el-input-number v-model="pricing.draft_per_min" :min="0" :precision="2" />
        </el-form-item>
        <el-form-item label="成片单价（/分钟）">
          <el-input-number v-model="pricing.final_per_min" :min="0" :precision="2" />
        </el-form-item>
        <el-form-item label="云端计价（/秒）">
          <el-input-number v-model="pricing.cloud_price_per_sec" :min="0" :precision="2" />
        </el-form-item>
        <el-form-item label="云端成本（/秒）">
          <el-input-number v-model="pricing.cloud_cost_per_sec" :min="0" :precision="2" />
        </el-form-item>
        <el-form-item label="云端最低购秒">
          <el-input-number v-model="pricing.cloud_min_purchase_sec" :min="1" />
        </el-form-item>
        <el-form-item label="模型梯度单价">
          <el-table :data="models" border size="small" max-height="200" style="width: 100%">
            <el-table-column label="模型" min-width="140">
              <template #default="s">{{ s.row.label }}</template>
            </el-table-column>
            <el-table-column label="样片/分" width="120">
              <template #default="s">
                <el-input-number v-model="rateRow(s.row.model_id).draft_per_min" :min="0" :precision="2" size="small" controls-position="right" />
              </template>
            </el-table-column>
            <el-table-column label="成片/分" width="120">
              <template #default="s">
                <el-input-number v-model="rateRow(s.row.model_id).final_per_min" :min="0" :precision="2" size="small" controls-position="right" />
              </template>
            </el-table-column>
            <el-table-column label="云端/秒" width="120">
              <template #default="s">
                <el-input-number v-model="rateRow(s.row.model_id).cloud_price_per_sec" :min="0" :precision="2" size="small" controls-position="right" />
              </template>
            </el-table-column>
          </el-table>
          <div class="hint">留空的字段沿用基础单价；未列模型按基础单价计费。</div>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="pricing.note" placeholder="定价说明（可选）" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="pricingVisible = false">取消</el-button>
        <el-button type="primary" @click="savePricing">保存</el-button>
      </template>
    </el-dialog>

    <!-- 整剧批量报价 -->
    <el-dialog v-model="quoteVisible" title="整剧批量报价" width="700px">
      <el-descriptions :column="3" border size="small" style="margin-bottom: 12px">
        <el-descriptions-item label="镜头数">{{ quoteSummary.shot_count ?? 0 }}</el-descriptions-item>
        <el-descriptions-item label="总时长">{{ quoteSummary.total_duration ?? 0 }}s</el-descriptions-item>
        <el-descriptions-item label="档位">{{ quoteSummary.quality === 'final' ? '成片' : '样片' }}</el-descriptions-item>
        <el-descriptions-item label="本地分钟额度">{{ quoteSummary.total_minutes ?? 0 }}</el-descriptions-item>
        <el-descriptions-item label="云端秒数">{{ quoteSummary.total_cloud_seconds ?? 0 }}</el-descriptions-item>
      </el-descriptions>
      <el-table v-if="quoteEpisodes.length" :data="quoteEpisodes" border size="small" max-height="160" style="margin-bottom: 12px">
        <el-table-column label="集数" width="80">
          <template #default="s">第 {{ s.row.episode }} 集</template>
        </el-table-column>
        <el-table-column label="镜头数" width="90">
          <template #default="s">{{ s.row.shot_count }}</template>
        </el-table-column>
        <el-table-column label="时长(秒)" width="100">
          <template #default="s">{{ s.row.total_duration }}</template>
        </el-table-column>
        <el-table-column label="计费分钟" width="100">
          <template #default="s">{{ s.row.total_minutes }}</template>
        </el-table-column>
        <el-table-column label="云端秒数" min-width="100">
          <template #default="s">{{ s.row.total_cloud_seconds }}</template>
        </el-table-column>
      </el-table>
      <el-table :data="quoteModels" border size="small" max-height="280">
        <el-table-column label="模型" min-width="180">
          <template #default="s">
            <div>{{ s.row.label }}</div>
            <div class="hint">{{ s.row.vendor }}</div>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="90">
          <template #default="s">
            <el-tag :type="s.row.available ? 'success' : 'info'" size="small">
              {{ s.row.available ? '可用' : '不可用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="计量" width="100">
          <template #default="s">{{ s.row.meter === 'cloud-seconds' ? '云端秒' : '渲染分钟' }}</template>
        </el-table-column>
        <el-table-column label="整剧金额" width="110">
          <template #default="s">{{ s.row.charge }}</template>
        </el-table-column>
        <el-table-column label="串行预计耗时" width="120">
          <template #default="s">≈{{ s.row.est_total_seconds }}s</template>
        </el-table-column>
      </el-table>
      <template #footer>
        <el-button @click="exportQuote('csv')">导出 CSV 报价单</el-button>
        <el-button @click="exportQuote('json')">导出 JSON</el-button>
        <el-button @click="quoteVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 素材一致性比对 -->
    <el-dialog v-model="compareVisible" title="素材一致性比对" width="640px">
      <el-space wrap>
        <el-select v-model="compareForm.asset_id_a" clearable placeholder="素材 A" style="width: 220px">
          <el-option v-for="a in assets" :key="a.id" :value="a.id" :label="`${a.name}（#${a.id}）`" />
        </el-select>
        <el-select v-model="compareForm.asset_id_b" clearable placeholder="素材 B" style="width: 220px">
          <el-option v-for="a in assets" :key="a.id" :value="a.id" :label="`${a.name}（#${a.id}）`" />
        </el-select>
        <el-button type="primary" @click="runCompare">比对</el-button>
      </el-space>
      <div v-if="compareResult" style="margin-top: 16px">
        <el-alert :type="compareResult.grade === 'same' ? 'success' : compareResult.grade === 'different' ? 'error' : 'warning'"
                   :title="compareResult.grade_text" :description="`相似度 ${(compareResult.similarity * 100).toFixed(0)}%`" show-icon />
        <el-descriptions :column="2" border size="small" style="margin-top: 12px">
          <el-descriptions-item label="种子一致">{{ compareResult.seed_match ? '是' : '否' }}</el-descriptions-item>
          <el-descriptions-item label="指纹一致">{{ compareResult.fingerprint_match ? '是' : '否' }}</el-descriptions-item>
          <el-descriptions-item label="比对方式">{{ compareResult.match_method === 'embedding' ? '特征向量精排' : '启发式指纹' }}</el-descriptions-item>
          <el-descriptions-item v-if="compareResult.embedding_similarity != null" label="向量相似度">{{ (compareResult.embedding_similarity * 100).toFixed(1) }}%</el-descriptions-item>
          <el-descriptions-item label="A 指纹">{{ compareResult.asset_a.fingerprint }}</el-descriptions-item>
          <el-descriptions-item label="B 指纹">{{ compareResult.asset_b.fingerprint }}</el-descriptions-item>
          <el-descriptions-item label="A 剧目">#{{ compareResult.asset_a.drama_id }}</el-descriptions-item>
          <el-descriptions-item label="B 剧目">#{{ compareResult.asset_b.drama_id }}</el-descriptions-item>
        </el-descriptions>
        <div v-if="compareResult.reasons?.length" style="margin-top: 10px">
          <el-tag v-for="r in compareResult.reasons" :key="r" size="small" effect="plain" style="margin: 2px">{{ r }}</el-tag>
        </div>
      </div>
    </el-dialog>

    <el-dialog v-model="reviewVisible" title="发布预审结果" width="680px">
      <el-result :icon="reviewIcon" :title="reviewTitle"
                 :sub-title="`评分 ${review.score} · 分镜 ${review.count?.shots ?? 0} 条`" />
      <el-alert v-if="review.status === 'pending'" type="warning" :closable="false" show-icon
                title="审核链路不可用，已挂起：未审核不等于通过，需人工复核后才能上架"
                :description="review.moderation?.unverified_reason || '视觉审核端点未配置或调用失败'"
                style="margin-bottom: 12px" />
      <el-table v-if="review.issues?.length" :data="review.issues" border size="small">
        <el-table-column prop="level" label="级别" width="90">
          <template #default="s"><el-tag :type="s.row.level === 'major' ? 'danger' : 'warning'">{{ s.row.level }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="code" label="规则" width="150" />
        <el-table-column prop="message" label="说明" />
        <el-table-column prop="shot_id" label="镜头" width="80" />
      </el-table>
      <el-alert v-else type="success" :closable="false" title="没有发现问题项" />
      <template #footer v-if="review.status === 'pending'">
        <el-button :loading="deciding" @click="decideReview('rejected')">驳回</el-button>
        <el-button type="primary" :loading="deciding" @click="decideReview('approved')">人工复核通过</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { Delete, Plus } from '@element-plus/icons-vue'
import request from '@/utils/request'
import { getTtsVoiceList } from '@/api/tts'

const dramas = ref<any[]>([])
const dramaId = ref<number>(1)
const tab = ref('asset')

const assets = ref<any[]>([])
const shots = ref<any[]>([])
const summary = ref<any>({ count: 0, total_duration: 0 })
const providers = ref<any>({ health: {}, cost: {} })
const models = ref<any[]>([])
const estimates = ref<any[]>([])
const pricing = ref<any>({ draft_per_min: 0, final_per_min: 0, cloud_price_per_sec: 0, cloud_cost_per_sec: 0, cloud_min_purchase_sec: 10, model_rates: {}, note: '' })
const pricingVisible = ref(false)
const quoteVisible = ref(false)
const quoteSummary = ref<any>({})
const quoteModels = ref<any[]>([])
const quoteEpisodes = ref<any[]>([])
const compareVisible = ref(false)
const compareForm = ref<any>({ asset_id_a: null, asset_id_b: null })
const compareResult = ref<any>(null)
const voices = ref<any[]>([])
const assetKind = ref('')
const crossOnly = ref(false)
const loadingAssets = ref(false)
const loadingShots = ref(false)
const saving = ref(false)

const assetVisible = ref(false)
const shotVisible = ref(false)
const reviewVisible = ref(false)
const reviewing = ref(false)
const review = ref<any>({})

const emptyAsset = () => ({
  id: 0, kind: 'character', name: '', description: '',
  ref_images: [], views: { front: '', side: '', back: '', expression: [] },
  seed: '', cross_drama: true, consistency: {}, voice_id: '', meta: {},
  owner_id: null, shared: false,
})
const assetForm = ref<any>(emptyAsset())
const refText = ref('')
const exprList = ref<any[]>([])

const emptyShot = () => ({ drama_id: dramaId.value, episode: 1, seq: undefined as number | undefined, title: '',
  prompt: '', dialogue: '', voice_id: '', duration_sec: 5, aspect: '9:16', character_ids: [], scene_id: undefined as number | undefined,
  shot_grid: { layout: '9', options: [] as any[] }, lighting: { preset: '', key: '', rim: '' }, extend: {}, replay_url: '', provider: 'auto', model_id: null as string | null })
const shotForm = ref<any>(emptyShot())

const characters = computed(() => assets.value.filter(a => a.kind === 'character' && a.status !== 'archived'))
const scenes = computed(() => assets.value.filter(a => a.kind === 'scene' && a.status !== 'archived'))

// ---- 多轨时间轴 ----
const tlEpisode = ref(1)
const savingTl = ref(false)
const exportingTl = ref(false)
const emptyTl = () => ({
  id: null, episode: tlEpisode.value, status: 'draft', output_url: '', duration: 0, error: '',
  config: {
    transition: { type: 'fade', duration: 0.4 },
    subtitle: { enabled: true, font_size: 26, color: 'white', margin_v: 80 },
    bgm: { url: '', volume: 0.3 },
    audio_tracks: [] as any[],
    size: '1080x1920', fps: 30,
  },
  tracks: { clips: [], subtitles: [], audio: { bgm: '', volume: 0.3 }, total: 0 },
})
const tl = ref<any>(emptyTl())
const tlTag = (s: string) => ({ ready: 'success', queued: 'info', exporting: 'warning', failed: 'danger', draft: 'info' } as any)[s] || 'info'
const pct = (sec: number) => {
  const total = Math.max(tl.value.tracks?.total || 0, 0.1)
  return `${Math.max(2, (sec / total) * 100)}%`
}
const shortUrl = (u: string) => (u || '').length > 34 ? '…' + u.slice(-30) : u

async function loadTimeline() {
  const res = unwrap(await request({ url: `/production/dramas/${dramaId.value}/timeline`, method: 'get', params: { episode: tlEpisode.value } }))
  tl.value = res
}

async function saveTimeline() {
  savingTl.value = true
  try {
    const res = unwrap(await request({
      url: `/production/dramas/${dramaId.value}/timeline`, method: 'put',
      data: { episode: tlEpisode.value, config: tl.value.config },
    }))
    tl.value = res
    ElMessage.success('时间轴已保存')
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '保存失败')
  } finally { savingTl.value = false }
}

function addTrack() {
  if (!Array.isArray(tl.value.config.audio_tracks)) tl.value.config.audio_tracks = []
  tl.value.config.audio_tracks.push({ type: 'bgm', url: '', volume: 0.3, start: 0, end: 0, fade_in: 0, fade_out: 0, loop: true })
}

function removeTrack(i: number) {
  tl.value.config.audio_tracks.splice(i, 1)
}

async function doExport() {
  if (!(tl.value.tracks?.clips || []).filter((c: any) => c.status === 'ready' || c.status === 'approved').length) {
    ElMessage.warning('该集还没有出片，先去分镜里出片')
    return
  }
  exportingTl.value = true
  try {
    if (!tl.value.id) await saveTimeline()
    const res = unwrap(await request({
      url: `/production/dramas/${dramaId.value}/timeline/export`, method: 'post',
      data: { episode: tlEpisode.value },
    }))
    ElMessage.success(`已提交导出，预估 ${res.estimate_minutes} 分钟额度`)
    await loadTimeline()
  } catch (e: any) {
    const d = e?.response?.data?.detail
    ElMessage.error(typeof d === 'string' ? d : (d?.message || '导出失败'))
  } finally { exportingTl.value = false }
}

const kindText = (k: string) => ({ character: '角色', scene: '场景', prop: '道具', costume: '服装', voice: '音色' } as any)[k] || k
const viewCount = (row: any) => {
  const v = row.views || {}
  const expr = Array.isArray(v.expression) ? v.expression : []
  return [v.front, v.side, v.back].filter(Boolean).length + expr.filter(Boolean).length
}
const busy = (row: any) => ['queued', 'generating'].includes(row.status)
const shotTag = (s: string) => ({ ready: 'success', approved: 'success', queued: 'info', generating: 'warning', failed: 'danger', draft: 'info' } as any)[s] || 'info'

const unwrap = (res: any) => (res && res.data !== undefined ? res.data : res)

async function loadDramas() {
  const res = unwrap(await request({ url: '/drama/list', method: 'get' }))
  dramas.value = res.list || res || []
  if (dramas.value.length && !dramas.value.some((d: any) => d.id === dramaId.value)) dramaId.value = dramas.value[0].id
}

async function loadAssets() {
  loadingAssets.value = true
  try {
    const params: any = { drama_id: dramaId.value }
    if (assetKind.value) params.kind = assetKind.value
    if (crossOnly.value) params.cross_drama = true
    const res = unwrap(await request({ url: '/production/assets', method: 'get', params }))
    assets.value = res.data || []
  } finally { loadingAssets.value = false }
}

async function loadShots() {
  loadingShots.value = true
  try {
    const res = unwrap(await request({ url: '/production/shots', method: 'get', params: { drama_id: dramaId.value } }))
    shots.value = res.data || []
    summary.value = res.summary || { count: 0, total_duration: 0 }
  } finally { loadingShots.value = false }
}

async function loadProviders() {
  providers.value = unwrap(await request({ url: '/production/providers', method: 'get' }))
  try {
    const m = unwrap(await request({ url: '/production/providers/models', method: 'get' }))
    models.value = m?.data || []
  } catch {
    models.value = []
  }
  await loadEstimates()
}

async function loadEstimates() {
  try {
    const res = unwrap(await request({
      url: '/production/providers/models/estimate', method: 'get',
      params: { duration: shotForm.value.duration_sec || 5, quality: 'draft' },
    }))
    estimates.value = res.data || []
  } catch {
    estimates.value = []
  }
}

// ---------- 定价设置（后台可配） ----------
function rateRow(modelId: string) {
  if (!pricing.value.model_rates) pricing.value.model_rates = {}
  if (!pricing.value.model_rates[modelId]) {
    pricing.value.model_rates[modelId] = { draft_per_min: undefined, final_per_min: undefined, cloud_price_per_sec: undefined, cloud_cost_per_sec: undefined }
  }
  return pricing.value.model_rates[modelId]
}

async function openPricing() {
  try {
    const res = unwrap(await request({ url: '/production/pricing', method: 'get' }))
    pricing.value = { ...pricing.value, ...(res.data || {}) }
    pricingVisible.value = true
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '读取定价失败') }
}

async function savePricing() {
  try {
    const res = unwrap(await request({ url: '/production/pricing', method: 'put', data: pricing.value }))
    pricing.value = { ...pricing.value, ...(res.data || {}) }
    ElMessage.success('定价已保存')
    pricingVisible.value = false
    loadEstimates()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '保存失败') }
}

// ---------- 整剧批量报价 ----------
async function openQuote() {
  quoteVisible.value = true
  try {
    const res = unwrap(await request({
      url: `/production/dramas/${dramaId.value}/quote`, method: 'get',
      params: { quality: 'draft' },
    }))
    quoteSummary.value = res.summary || {}
    quoteModels.value = res.data || []
    quoteEpisodes.value = res.by_episode || []
  } catch (e: any) {
    quoteSummary.value = {}
    quoteModels.value = []
    quoteEpisodes.value = []
    ElMessage.error(e?.response?.data?.detail || '报价失败')
  }
}

async function exportQuote(format: string) {
  try {
    const res: any = await request({
      url: `/production/dramas/${dramaId.value}/quote/export`,
      method: 'get',
      params: { quality: 'draft', format },
      responseType: 'blob',
    })
    const blob = res instanceof Blob ? res : new Blob([res as any])
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `quote_${dramaId.value}.${format}`
    document.body.appendChild(a)
    a.click()
    a.remove()
    URL.revokeObjectURL(url)
    ElMessage.success('报价单已导出')
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '导出失败') }
}

// ---------- 素材一致性比对 ----------
function openCompare() {
  compareForm.value = { asset_id_a: null, asset_id_b: null }
  compareResult.value = null
  compareVisible.value = true
}

async function runCompare() {
  if (!compareForm.value.asset_id_a || !compareForm.value.asset_id_b) {
    ElMessage.warning('请选择两个素材')
    return
  }
  try {
    const res = unwrap(await request({ url: '/production/assets/compare', method: 'post', data: compareForm.value }))
    compareResult.value = res.data || null
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '比对失败') }
}

async function loadVoices() {
  try {
    const res = unwrap(await getTtsVoiceList())
    voices.value = res?.items || []
  } catch {
    voices.value = []
  }
}

function reloadAll() { loadAssets(); loadShots(); loadTimeline() }

function openAsset(row?: any) {
  assetForm.value = row ? JSON.parse(JSON.stringify(row)) : emptyAsset()
  if (!assetForm.value.views || typeof assetForm.value.views !== 'object') assetForm.value.views = { front: '', side: '', back: '', expression: [] }
  assetForm.views.expression = assetForm.views.expression || []
  refText.value = (assetForm.value.ref_images || []).join('\n')
  exprList.value = (assetForm.views.expression || []).map((x: any) =>
    typeof x === 'string' ? { name: '', url: x } : { name: x.name || '', url: x.url || '' })
  // 老数据种子存在 meta.seed，回填到顶层 seed 做兼容
  if (!assetForm.value.seed && assetForm.value.meta?.seed != null) assetForm.value.seed = String(assetForm.value.meta.seed)
  assetVisible.value = true
}

async function saveAsset() {
  saving.value = true
  try {
    const payload: any = { ...assetForm.value }
    payload.ref_images = refText.value.split('\n').map(s => s.trim()).filter(Boolean)
    const v = assetForm.value.views || {}
    payload.views = {
      front: (v.front || '').trim(),
      side: (v.side || '').trim(),
      back: (v.back || '').trim(),
      expression: exprList.value.filter(e => e.url).map(e => ({ name: e.name || '', url: e.url })),
    }
    payload.seed = (assetForm.value.seed || '').trim() || null
    payload.cross_drama = !!assetForm.value.cross_drama
    if (payload.id) {
      delete payload.id; delete payload.tenant_id; delete payload.created_at; delete payload.updated_at
      await request({ url: `/production/assets/${assetForm.value.id}`, method: 'patch', data: payload })
    } else {
      delete payload.id
      payload.drama_id = dramaId.value
      await request({ url: '/production/assets', method: 'post', data: payload })
    }
    ElMessage.success('已保存')
    assetVisible.value = false
    loadAssets()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '保存失败')
  } finally { saving.value = false }
}

async function archiveAsset(row: any) {
  await request({ url: `/production/assets/${row.id}`, method: 'delete' })
  ElMessage.success('已归档')
  loadAssets()
}

async function _uploadFile(file: File): Promise<string> {
  const fd = new FormData()
  fd.append('file', file)
  fd.append('asset_type', 'image')
  const res = unwrap(await request({ url: '/asset/upload', method: 'post', data: fd }))
  return res?.url || res?.data?.url || ''
}

async function uploadView(opt: any, field: string) {
  const url = await _uploadFile(opt.file)
  if (url) assetForm.value.views[field] = url
}

async function uploadExpr(opt: any, idx: number) {
  const url = await _uploadFile(opt.file)
  if (url && exprList.value[idx]) exprList.value[idx].url = url
}

function openShot() { shotForm.value = emptyShot(); shotVisible.value = true; loadEstimates() }

async function saveShot() {
  saving.value = true
  try {
    const data: any = { ...shotForm.value, drama_id: dramaId.value }
    if (!data.seq) delete data.seq
    if (!data.scene_id) delete data.scene_id
    await request({ url: '/production/shots', method: 'post', data })
    ElMessage.success('已创建')
    shotVisible.value = false
    loadShots()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '创建失败')
  } finally { saving.value = false }
}

async function render(row: any, quality: 'draft' | 'final') {
  try {
    await request({ url: `/production/shots/${row.id}/render`, method: 'post', data: { quality, provider: row.provider || 'auto', model_id: row.model_id || null } })
    ElMessage.success(quality === 'draft' ? '已提交样片' : '已提交成片')
    loadShots()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '提交失败') }
}

async function rerender(row: any) {
  try {
    await request({ url: `/production/shots/${row.id}/rerender`, method: 'post', data: { quality: 'final', provider: row.provider || 'auto', model_id: row.model_id || null } })
    ElMessage.success('已提交重拍（只重跑这一条）')
    loadShots()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '提交失败') }
}

async function delShot(row: any) {
  await request({ url: `/production/shots/${row.id}`, method: 'delete' })
  ElMessage.success('已删除')
  loadShots()
}

async function submitReview() {
  reviewing.value = true
  try {
    review.value = unwrap(await request({ url: `/production/dramas/${dramaId.value}/submit-review`, method: 'post' }))
    reviewVisible.value = true
    loadShots()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '预审失败')
  } finally { reviewing.value = false }
}

const deciding = ref(false)
const reviewIcon = computed(() => review.value.status === 'approved' ? 'success'
  : review.value.status === 'pending' ? 'warning' : 'error')
const reviewTitle = computed(() => review.value.status === 'approved' ? '预审通过'
  : review.value.status === 'pending' ? '挂起待人工复核' : '预审驳回')

async function decideReview(status: 'approved' | 'rejected') {
  deciding.value = true
  try {
    review.value = unwrap(await request({
      url: `/production/reviews/${review.value.id}/decide`, method: 'post',
      data: { status, note: status === 'approved' ? '前端人工复核通过' : '前端人工复核驳回' },
    }))
    ElMessage.success(status === 'approved' ? '已复核通过，镜头放行' : '已驳回')
    reviewVisible.value = false
    loadShots()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '复核失败')
  } finally { deciding.value = false }
}

let timer: any = null
onMounted(async () => {
  await loadDramas()
  await Promise.all([loadAssets(), loadShots(), loadProviders(), loadTimeline(), loadVoices()])
  timer = setInterval(() => {
    if (shots.value.some(busy)) loadShots()
    if (['queued', 'exporting'].includes(tl.value.status)) loadTimeline()
  }, 2500)
})
onUnmounted(() => { if (timer) clearInterval(timer) })
</script>

<style scoped>
.prod-page { padding: 16px; }
.prod-head { margin-bottom: 12px; }
.head-row { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px; }
.label { color: #606266; font-size: 13px; }
.hint { color: #909399; font-size: 12px; }
.toolbar { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.gap { display: inline-block; width: 10px; }
.prod-tabs :deep(.el-tabs__item) { font-size: 14px; }
.tl-err { margin-bottom: 8px; }
.tl-tracks { margin-bottom: 12px; }
.tl-row { display: flex; align-items: stretch; gap: 8px; margin-bottom: 6px; }
.tl-key { width: 56px; flex: 0 0 56px; font-size: 12px; color: #606266; padding-top: 6px; }
.tl-lane { flex: 1; display: flex; gap: 2px; min-height: 34px; background: #fafafa; border-radius: 4px; padding: 2px; overflow: hidden; }
.tl-clip { background: #ecf5ff; border: 1px solid #d9ecff; border-radius: 4px; padding: 4px 6px; font-size: 12px;
  display: flex; align-items: center; gap: 4px; overflow: hidden; white-space: nowrap; }
.tl-clip-txt { color: #409eff; }
.tl-clip-dur { color: #909399; }
.tl-thumb-dot { width: 6px; height: 6px; border-radius: 50%; background: #f56c6c; flex: 0 0 6px; }
.tl-thumb-dot.ready { background: #67c23a; }
.tl-lane-sub { background: #fdf6ec; }
.tl-sub { background: #faecd8; border-radius: 3px; border: 1px solid #f3d19e; font-size: 12px; padding: 4px 6px;
  overflow: hidden; white-space: nowrap; text-overflow: ellipsis; color: #b88230; }
.tl-lane-audio { background: #f0f9eb; align-items: center; padding: 6px 8px; }
.tl-bgm { font-size: 12px; color: #529b2e; }
.tl-config :deep(.el-form-item) { margin-bottom: 8px; }
.audio-track { border: 1px solid #ebeef5; border-radius: 6px; padding: 8px; margin-bottom: 8px; background: #fafafa; }
.audio-track-sub { margin-top: 6px; }
.view-cell { display: flex; flex-direction: column; gap: 6px; }
.thumb { width: 100%; height: 64px; object-fit: cover; border-radius: 4px; border: 1px solid #ebeef5; }
.expr-list { display: flex; flex-direction: column; gap: 8px; width: 100%; }
.expr-row { display: flex; align-items: center; gap: 8px; }
.expr-row .thumb { width: 64px; height: 64px; flex: 0 0 64px; }
.grid-block { display: flex; flex-direction: column; gap: 8px; width: 100%; }
.grid-block .expr-row { width: 100%; }
</style>
