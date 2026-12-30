import sys, json

d = json.load(sys.stdin)
PREFIX = "#/components/schemas/"

rows = []
for path, ops in d["paths"].items():
    for m in ("post", "put", "patch", "delete"):
        if m not in ops:
            continue
        op = ops[m]
        ref = "(no-body)"
        try:
            s = op["requestBody"]["content"]
            schema = list(s.values())[0].get("schema", {})
            ref = schema.get("$ref") or schema.get("title") or "(inline)"
        except (KeyError, IndexError):
            pass
        ref = ref.replace(PREFIX, "")
        tag = (op.get("tags") or [""])[0]
        rows.append((m.upper(), path, ref, tag, op.get("summary", "")))

print(f"{'METHOD':6} {'PATH':42} {'BODY':22} {'TAG':14} SUMMARY")
print("-" * 110)
for r in sorted(rows, key=lambda x: (x[3], x[1])):
    print(f"{r[0]:6} {r[1]:42} {r[2]:22} {r[3]:14} {r[4][:30]}")
