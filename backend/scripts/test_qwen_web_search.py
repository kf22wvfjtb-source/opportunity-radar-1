"""Manual test: verify Qwen DashScope web_search works."""
import asyncio
from app.llm.openai_provider import OpenAICompatibleProvider
from app.config import settings


async def main():
    provider = OpenAICompatibleProvider(
        api_key=settings.qwen_api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        model_map={"standard": "qwen-plus"},
    )
    result = await provider.analyze(
        prompt="What is the current pricing of Linear.app project management tool? Respond in JSON with fields: name, url, pricing.",
        model="standard",
        enable_search=True,
    )
    print("Web search result:")
    print(result[:500])


if __name__ == "__main__":
    asyncio.run(main())
