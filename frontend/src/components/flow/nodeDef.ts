export const nodeTypesDef = [
  {
    type: "llm_script",
    label: "剧本生成(LLM)",
    icon: "📝",
    category: "ai",
    inputs: [
      { name: "text_in", label: "追加文本", type: "string", optional: true }
    ],
    outputs: [
      { name: "script", label: "剧本文本", type: "string" }
    ],
    defaultConfig: {
      model: "qwen3.5:7b",
      system_prompt: "你是专业短剧编剧，输出简短适合数字人朗读的短剧剧本，不要多余解释。",
      user_prompt: ""
    }
  },
  {
    type: "tts",
    label: "语音合成TTS",
    icon: "🔊",
    category: "ai",
    inputs: [
      { name: "text_in", label: "输入文本", type: "string" }
    ],
    outputs: [
      { name: "audio_url", label: "音频地址", type: "url" },
      { name: "text", label: "原文", type: "string" }
    ],
    defaultConfig: {
      voice_id: "zh-CN-YunyangNeural"
    }
  },
  {
    type: "avatar",
    label: "数字人Avatar",
    icon: "👤",
    category: "ai",
    inputs: [
      { name: "ref_img_in", label: "人像参考图", type: "url" },
      { name: "audio_in", label: "驱动音频", type: "url" }
    ],
    outputs: [
      { name: "video_url", label: "数字人视频", type: "url" }
    ],
    defaultConfig: {
      cfg_scale: 1.0,
      fps: 25
    }
  },
  {
    type: "bgm_mix",
    label: "BGM混音",
    icon: "🎵",
    category: "audio",
    inputs: [
      { name: "vocal_in", label: "人声", type: "url" },
      { name: "bgm_in", label: "背景音乐", type: "url" }
    ],
    outputs: [
      { name: "mix_audio_url", label: "混音音频", type: "url" }
    ],
    defaultConfig: {
      vocal_volume: 0.9,
      bgm_volume: 0.3
    }
  },
  {
    type: "render",
    label: "视频合成渲染",
    icon: "🎬",
    category: "video",
    inputs: [
      { name: "video_in", label: "视频流", type: "url" },
      { name: "audio_in", label: "配音音频", type: "url" }
    ],
    outputs: [
      { name: "final_video_url", label: "成片地址", type: "url" }
    ],
    defaultConfig: {
      resolution: "1080x1920",
      fps: 25
    }
  },
  {
    type: "asr",
    label: "语音识别ASR",
    icon: "🎤",
    category: "ai",
    inputs: [
      { name: "audio_in", label: "音频", type: "url" }
    ],
    outputs: [
      { name: "text", label: "识别文本", type: "string" }
    ],
    defaultConfig: {}
  },
  {
    type: "asset_image",
    label: "图片素材",
    icon: "🖼️",
    category: "asset",
    inputs: [],
    outputs: [
      { name: "img_url", label: "图片地址", type: "url" }
    ],
    defaultConfig: {
      url: ""
    }
  },
  {
    type: "asset_audio",
    label: "音频素材",
    icon: "💿",
    category: "asset",
    inputs: [],
    outputs: [
      { name: "audio_url", label: "音频地址", type: "url" }
    ],
    defaultConfig: {
      url: ""
    }
  }
]

export const nodeCategory = [
  { key: "ai", label: "AI能力" },
  { key: "audio", label: "音频处理" },
  { key: "video", label: "视频处理" },
  { key: "asset", label: "素材库" }
]

