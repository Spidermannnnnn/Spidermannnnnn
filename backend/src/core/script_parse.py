import re

_LINE = re.compile(r"^\s*(?:[（【(]\s*([^）】)：:]{1,20})\s*[）】)]\s*[:：]?)?\s*(?:([^：:]{1,20})\s*[:：])?\s*(.*)$")

def parse_script(text):
    out = []
    last = "旁白"
    for raw in (text or "").splitlines():
        s = raw.strip()
        if not s or s.startswith("#") or s.startswith("//"):
            continue
        m = _LINE.match(s)
        brk = (m.group(1) or "").strip()
        col = (m.group(2) or "").strip()
        line = (m.group(3) or "").strip()
        speaker = brk or col
        if not line and speaker:
            last = speaker
            continue
        if not line:
            continue
        if not speaker:
            speaker = last
        last = speaker
        out.append({"speaker": speaker, "line": line})
    return out

def align_lines_to_shots(lines, shot_count):
    out = {}
    n = min(len(lines), shot_count)
    for i in range(n):
        out[i + 1] = dict(lines[i])
    if len(lines) > shot_count and shot_count >= 1:
        merged = "\n".join(x["line"] for x in lines[shot_count - 1:])
        spks = []
        for x in lines[shot_count - 1:]:
            if x["speaker"] not in spks:
                spks.append(x["speaker"])
        out[shot_count] = {"speaker": "/".join(spks), "line": merged}
    return out

async def attach_voice(mapping, resolver):
    result = {}
    for seq, d in mapping.items():
        v = await resolver(d.get("speaker") or "")
        result[seq] = {"speaker": d.get("speaker"), "line": d.get("line"), "voice": v}
    return result

if __name__ == "__main__":
    s = "小明：一个年轻人在咖啡店推门进来\n（旁白）店里很安静\n小红：你来了。"
    print(parse_script(s))
    print(align_lines_to_shots(parse_script(s), 3))
