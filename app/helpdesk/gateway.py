from openai import OpenAI

from .ports import ModelGateway


class OpenAICompatibleGateway(ModelGateway):
    """O único ponto da aplicação que fala com o AI Gateway."""

    def __init__(self, url: str, api_key: str):
        self._client = OpenAI(base_url=url, api_key=api_key)

    def complete(self, capability: str, task: str, content: str) -> str:
        response = self._client.chat.completions.create(
            model=capability,
            messages=[{"role": "user", "content": f"TASK: {task}\n{content}"}],
        )
        return response.choices[0].message.content
