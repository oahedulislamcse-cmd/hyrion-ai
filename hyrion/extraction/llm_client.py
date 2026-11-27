"""One small wrapper around any OpenAI-compatible chat API (Groq now, Ollama optionally later)."""
import json
import os
import time

from dotenv import load_dotenv
from openai import BadRequestError, OpenAI, RateLimitError
from pydantic import BaseModel, ValidationError

load_dotenv()  # reads GROQ_API_KEY from the .env file

PROVIDERS = {
    "groq": {"base_url": "https://api.groq.com/openai/v1", "key_env": "GROQ_API_KEY", "model": "openai/gpt-oss-20b"},
    "ollama": {"base_url": "http://localhost:11434/v1", "key_env": None, "model": "gpt-oss:20b"},
}


class ExtractionFailed(Exception):
    """Raised when the LLM gives no valid answer after all retries."""


class LLMClient:
    def __init__(self, provider: str = "groq", model: str = None):
        config = PROVIDERS[provider]
        api_key = os.getenv(config["key_env"]) if config["key_env"] else "not-needed"
        if not api_key:
            raise RuntimeError(f"{config['key_env']} is missing. Add it to your .env file.")
        self.provider = provider
        self.model = model or config["model"]
        self.client = OpenAI(base_url=config["base_url"], api_key=api_key, max_retries=0, timeout=90)

    def extract(self, system_prompt: str, text: str, schema_model: type, max_retries: int = 3) -> tuple:
        """Ask the LLM to fill schema_model from text. Returns (validated object, usage info)."""
        request = {
            "model": self.model,
            "max_tokens": 3000,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": text},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema_model.__name__, "schema": schema_model.model_json_schema()},
            },
        }
        if self.provider == "groq":
            request["extra_body"] = {"reasoning_effort": "low"}  # fewer hidden reasoning tokens

        last_error = None
        for attempt in range(1, max_retries + 1):
            try:
                response = self.client.chat.completions.create(**request)
                content = response.choices[0].message.content or ""
                result = schema_model.model_validate(json.loads(content))
                usage = response.usage
                return result, {
                    "model": self.model,
                    "attempts": attempt,
                    "prompt_tokens": usage.prompt_tokens if usage else None,
                    "completion_tokens": usage.completion_tokens if usage else None,
                    "total_tokens": usage.total_tokens if usage else None,
                }
            except RateLimitError as error:
                last_error = error
                print(f"  Rate limit (attempt {attempt}): {error}")
                time.sleep(20 * attempt)  # wait longer after each rate-limit hit
            except (json.JSONDecodeError, ValidationError) as error:
                last_error = error  # bad JSON or wrong fields: try again
            except BadRequestError as error:
                last_error = error  # Groq could not produce valid JSON (400): try again
        raise ExtractionFailed(f"No valid result after {max_retries} attempts: {last_error}")