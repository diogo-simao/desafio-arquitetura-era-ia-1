from openai import OpenAI

from . import config
from .ports import ModelGateway


class OpenAICompatibleGateway(ModelGateway):
    def __init__(self):
        self._client = OpenAI(api_key=config.GATEWAY_API_KEY, base_url=config.GATEWAY_URL, max_retries=0)

    def complete(self, capability: str, task: str, content: str) -> str:
        response = self._client.chat.completions.create(
            model=capability,
            messages=[{"role": "user", "content": f"TASK: {task}\n{content}"}],
        )
        return response.choices[0].message.content
