import sys, json

d = json.load(sys.stdin)
PREFIX = "#/components/schemas/"
schemas = d.get("components", {}).get("schemas", {})

def required_of(name):
    s = schemas.get(name, {})
    return s.get("required", [])

print("=== 写接口 + 请求体必填字段 ===")
for path, ops in d["paths"].items():
    for m in ("post", "put", "patch"):
        if m not in ops:
            continue
        op = ops[m]
        try:
            schema = list(op["requestBody"]["content"].values())[0].get("schema", {})
        except (KeyError, IndexError):
            continue
        name = (schema.get("$ref") or "").replace(PREFIX, "")
        if schema.get("type") == "array":
            name = "array<" + ((schema.get("items") or {}).get("$ref") or "").replace(PREFIX, "") + ">"
        req = required_of(name) if name else []
        print(f"{m.upper():6} {path:42} {name:24} required={req}")
