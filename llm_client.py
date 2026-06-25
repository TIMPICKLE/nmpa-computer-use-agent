# ============================================================
# LLM Client - talks to mimo API (OpenAI-compatible)
# Sends screenshots + conversation to the vision model and
# retrieves structured tool-call actions back.
# ============================================================

import json
import time
from openai import OpenAI
import config


class LLMClient:
    """Wraps two APIs: mimo for vision (screenshots + tool calls),
    glm-latest for text/reasoning (data extraction)."""

    def __init__(self, vision_base_url=None, vision_api_key=None,
                 vision_model=None, text_base_url=None, text_api_key=None,
                 text_model=None):
        # Vision client (mimo) — sees screenshots, returns tool calls
        self.vision_client = OpenAI(
            base_url=vision_base_url or config.VISION_API_BASE_URL,
            api_key=vision_api_key or config.VISION_API_KEY,
        )
        self.vision_model = vision_model or config.VISION_MODEL

        # Text client (glm-latest) — reasoning / data extraction
        self.text_client = OpenAI(
            base_url=text_base_url or config.TEXT_API_BASE_URL,
            api_key=text_api_key or config.TEXT_API_KEY,
        )
        self.text_model = text_model or config.TEXT_MODEL

        self.max_retries = 3
        self.retry_delay = 5

    def chat(self, messages, tools=None):
        """Send messages (with screenshot) to the VISION model (mimo).

        Returns the raw OpenAI ChatCompletion response object.
        """
        for attempt in range(self.max_retries):
            try:
                kwargs = {
                    "model": self.vision_model,
                    "messages": messages,
                    "max_tokens": 8192,
                }
                if tools:
                    kwargs["tools"] = tools
                    kwargs["tool_choice"] = "auto"
                response = self.vision_client.chat.completions.create(**kwargs)
                return response
            except Exception as e:
                err = str(e)
                print(f"  [LLM] Attempt {attempt+1}/{self.max_retries} failed: {err[:200]}")
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay)
        raise RuntimeError("LLM API failed after max retries")

    def extract(self, messages):
        """Use the TEXT model (glm-latest) to extract/summarise data."""
        for attempt in range(self.max_retries):
            try:
                response = self.text_client.chat.completions.create(
                    model=self.text_model,
                    messages=messages,
                    max_tokens=8192,
                )
                return response.choices[0].message.content or ""
            except Exception as e:
                print(f"  [LLM-extract] Attempt {attempt+1} failed: {str(e)[:200]}")
                if attempt < self.max_retries - 1:
                    time.sleep(self.retry_delay)
        return ""