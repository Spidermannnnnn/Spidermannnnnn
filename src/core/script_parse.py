# -*- coding: utf-8 -*-
"""剧本解析: 剧本文本 -> (角色, 台词) -> 按 seq 对齐到镜头

纯函数, 无副作用, 不依赖项目任何模块, 可单独跑测试。
对应功能: 生成视频根据剧本实时匹配角色对话 —— 第1步
"""
import re
import json

# 括号型角色前缀: "（旁白）xxx" / "【画外音】xxx"  —— 优先匹配, 不要求冒号
_BRACKET = re.compile(r"^\s*[（(【]\s*([^）)】]{1,20}?)\s*[）)】]\s*(.*?)$")
# 冒号型角色前缀:  "小明：xxx" / "小明:xxx"  —— 角色名不含空格与冒号
_COLON = re.compile(r"^\s*([^：:\s]{1,20})\s*[:：]\s*(.*?)$")

# 整行注释/标记: # // 以及常见舞台提示（整行括号包裹的当作提示而非台词说话人）
_COMMENT = re.compile(r"^\s*(?:#|//|--)")
_STAGE = re.compile(r"^\s*[（【(].*[）】)]\s*$")  # 整行括号 = 舞台提示, 归旁白


def parse_script(text):
    """剧本文本 -> [{\"speaker\": 角色, \"line\": 台词}, ...]

    规则:
      - 空行 / # // -- 注释行  跳过
      - "角色：台词"       -> speaker=角色
      - "（旁白）台词"      -> speaker=旁白
      - 无角色前缀的行       -> speaker=旁白 (继承上一行角色? 这里选择旁白, 见 inherit)
      - 整行被括号包裹        -> 舞台提示, speaker=旁白
    """
    out = []
    last_speaker = "旁白"
    for raw in (text or "").splitlines():
        s = raw.strip()
        if not s or _COMMENT.match(s):
            continue
        if _STAGE.match(s):
            # 舞台提示: 去掉外层括号, 作为旁白台词
            inner = s[1:-1].strip()
            if inner:
                out.append({"speaker": "旁白", "line": inner})
            last_speaker = "旁白"
            continue
        speaker, line = "", ""
        mb = _BRACKET.match(s)
        mc = _COLON.match(s)
        if mb:
            # （旁白）台词  —— 括号里是角色
            speaker, line = mb.group(1).strip(), mb.group(2).strip()
        elif mc:
            # 小明：台词
            speaker, line = mc.group(1).strip(), mc.group(2).strip()
        if not line:
            # 没有可识别前缀(或前缀后无内容): 整行当台词, 继承上一说话人
            speaker, line = last_speaker, s
        out.append({"speaker": speaker, "line": line})
        last_speaker = speaker
    return out


def align_lines_to_shots(lines, shot_count):
    """台词列表按序对齐到镜头 -> {seq(int): {"speaker","line"}}

    - 台词多于镜头: 多出的台词并入最后一个镜头的 line (换行拼接)
    - 镜头多于台词: 没有台词的镜头不在返回字典里 (调用方按静音处理)
    - seq 从 1 开始
    """
    result = {}
    n = int(shot_count or 0)
    if n <= 0 or not lines:
        return result
    m = min(len(lines), n)
    for i in range(m):
        result[i + 1] = {"speaker": lines[i]["speaker"], "line": lines[i]["line"]}
    # 台词多于镜头: 余下并进最后一个镜头
    if len(lines) > n:
        extra = lines[n:]
        merged = result[n].get("line", "")
        joined = "\n".join([merged] + [e["line"] for e in extra if e.get("line")])
        speakers = []
        for e in [result[n]] + extra:
            sp = e.get("speaker")
            if sp and sp not in speakers:
                speakers.append(sp)
        result[n] = {"speaker": "/".join(speakers), "line": joined}
    return result


def build_voice_map(characters):
    """角色音色配置列表 -> {角色名: voice_id}"""
    vm = {}
    for c in characters or []:
        name = (c.get("name") or "").strip() if isinstance(c, dict) else str(c)
        vid = (c.get("voice") or c.get("voice_id") or "").strip() if isinstance(c, dict) else ""
        if name:
            vm[name] = vid or None
    return vm


def attach_voice(aligned, voice_map, default_voice=None):
    """给对齐结果补 voice 字段: {seq: {speaker,line,voice}}"""
    out = {}
    for seq, d in (aligned or {}).items():
        sp = d.get("speaker") or ""
        vid = voice_map.get(sp) if voice_map else None
        out[seq] = {"speaker": sp, "line": d.get("line", ""),
                    "voice": vid or default_voice or None}
    return out


_SELFTEST = """\
小明：一个年轻人在咖啡店推门进来
（旁白）店里很安静，只有咖啡机的声音
小红：你来了。
小明：……我迟到了。
# 这是注释行
（这是一段舞台提示）
没人说话的一行继承上一位
"""


def _selftest():
    print("=== parse_script ===")
    lines = parse_script(_SELFTEST)
    for i, d in enumerate(lines, 1):
        print("  %d. [%s] %s" % (i, d["speaker"], d["line"][:34]))
    print("\n=== align (镜头数=4) ===")
    al = align_lines_to_shots(lines, 4)
    for seq in sorted(al):
        print("  seq=%d [%s] %s" % (seq, al[seq]["speaker"], al[seq]["line"][:34]))
    print("\n=== align (镜头数=3, 台词多于镜头->并入末镜) ===")
    al2 = align_lines_to_shots(lines, 3)
    for seq in sorted(al2):
        print("  seq=%d [%s] %s" % (seq, al2[seq]["speaker"], al2[seq]["line"][:50].replace("\n", " / ")))
    print("\n=== attach_voice ===")
    vm = build_voice_map([
        {"name": "小明", "voice": "zh-CN-YunxiNeural"},
        {"name": "小红", "voice": "zh-CN-XiaoxiaoNeural"},
        {"name": "旁白", "voice": "zh-CN-YunjianNeural"},
    ])
    full = attach_voice(al, vm)
    print(json.dumps(full, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _selftest()
