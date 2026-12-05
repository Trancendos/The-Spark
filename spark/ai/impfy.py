import httpx
from spark.core.config import settings

SYSTEM = """You are Impfy, the engineering intelligence inside The Spark. Be evidence-driven. Never claim a repair is successful until deterministic validation proves it. Prefer minimum-risk changes. Separate observation, hypothesis, proposed repair, validation and prevention."""


class ImpfyClient:
    def __init__(self):
        self.base_url = settings.impfy_base_url.rstrip("/")
        self.model = settings.impfy_model

    async def chat(self, prompt: str, context: str = "") -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"CONTEXT:\n{context}\n\nTASK:\n{prompt}"},
            ],
            "temperature": 0.15,
        }
        async with httpx.AsyncClient(timeout=settings.impfy_timeout) as client:
            r = await client.post(f"{self.base_url}/chat/completions", json=payload)
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
