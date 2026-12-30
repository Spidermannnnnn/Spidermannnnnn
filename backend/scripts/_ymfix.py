import io, re, shutil, time
p = "E:/Project/ai_drama_saas/tools/mediamtx/mediamtx.yml"
shutil.copy(p, p + ".bak_pyfix_" + str(int(time.time())))
t = io.open(p, encoding="utf-8").read()
new = (
"authInternalUsers:\n"
"  - user: dramapusher\n"
"    pass: Dr@maPush_8554_x9K2\n"
"    permissions:\n"
"      - action: publish\n"
"      - action: read\n"
"  - user: any\n"
"    pass:\n"
"    permissions:\n"
"      - action: read\n"
)
if re.search(r"(?ms)^authInternalUsers:\s*\r?\n(?:[ \t]+.*\r?\n)*", t):
    t = re.sub(r"(?ms)^authInternalUsers:\s*\r?\n(?:[ \t]+.*\r?\n|(?=\S))*", new, t, count=1)
else:
    t = t.rstrip() + "\n\n" + new
io.open(p, "w", encoding="utf-8").write(t)
print([l for l in io.open(p, encoding="utf-8").read().splitlines() if l.strip().startswith(("user:", "pass:", "action:", "authInternalUsers"))][:8])
