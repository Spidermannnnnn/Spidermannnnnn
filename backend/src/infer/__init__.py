"""渲染推理层：TTS / 数字人 / 音视频合成

三个子模块按「外部依赖轻重」分层，避免把 torch、gradio 这类重依赖塞进主后端 venv：
- ffmpeg_merge: 只依赖 ffmpeg 可执行文件
- edge_tts:    纯 aiohttp，直接用本机 edge-tts 仓库
- musetalk:    独立 torch 环境，子进程调用，主进程只拼命令和收产物
"""
