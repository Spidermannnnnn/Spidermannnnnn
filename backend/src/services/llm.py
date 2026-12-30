import aiohttp

async def generate_script(model: str, system_prompt: str, user_prompt: str):
    url = "http://127.0.0.1:11434/api/chat"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "stream": False
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=payload, timeout=120) as resp:
            if resp.status != 200:
                raise Exception(f"Ollama 请求失败 status={resp.status}")
            data = await resp.json()
            content = data.get("message", {}).get("content", "")
            return content.strip()
