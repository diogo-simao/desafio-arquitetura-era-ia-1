import asyncio
from collections.abc import AsyncIterator

from openai import AsyncOpenAI, OpenAIError

from .ports import ModelGateway, ModelUnavailable


class OpenAICompatibleGateway(ModelGateway):
    """O único ponto da aplicação que fala com o AI Gateway."""

    def __init__(self, url: str, api_key: str):
        # Retry e fallback moram no gateway. Um retry aqui multiplicaria os de lá.
        self._client = AsyncOpenAI(base_url=url, api_key=api_key, max_retries=0)

    async def complete(self, capability: str, task: str, content: str, deadline: float) -> str:
        try:
            async with asyncio.timeout(deadline):
                response = await self._client.chat.completions.create(
                    model=capability, messages=self._messages(task, content))
        except (OpenAIError, TimeoutError) as error:
            raise ModelUnavailable(f"{capability}: {error!r}") from error
        return response.choices[0].message.content

    async def stream(self, capability: str, task: str, content: str, deadline: float) -> AsyncIterator[str]:
        response = None
        finished = False
        try:
            async with asyncio.timeout(deadline):
                response = await self._client.chat.completions.create(
                    model=capability, messages=self._messages(task, content), stream=True)
            while True:
                async with asyncio.timeout(deadline):
                    chunk = await anext(response, None)
                if chunk is None:
                    break
                for choice in chunk.choices:
                    finished = finished or choice.finish_reason is not None
                    if choice.delta.content:
                        yield choice.delta.content
        except (OpenAIError, TimeoutError) as error:
            raise ModelUnavailable(f"{capability}: {error!r}") from error
        finally:
            if response is not None:
                await response.close()
        if not finished:
            raise ModelUnavailable(f"{capability}: o stream terminou antes do fim da geração")

    @staticmethod
    def _messages(task: str, content: str) -> list[dict]:
        return [{"role": "user", "content": f"TASK: {task}\n{content}"}]
