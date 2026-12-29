"""Talks to a language model through the OpenAI-style chat API.

llama.cpp, Ollama, vLLM and most hosted providers all offer this API, so changing the
model is a change of settings, not of code.
"""

import http.client
import json
import urllib.error
import urllib.request
from typing import Any

from .answering import ModelBusy, ModelTooSlow, ModelUnavailable


class OpenAiCompatibleModel:
    def __init__(
        self,
        *,
        base_url: str,
        name: str,
        api_key: str = "",
        timeout_seconds: float = 300,
        max_tokens: int = 800,
        reasoning_effort: str = "",
    ) -> None:
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("The address of the language model must start with http(s)://")
        self.name = name
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._models_url = base_url.rstrip("/") + "/models"
        # Some hosted providers refuse the name that Python gives itself.
        self._headers = {"User-Agent": "chat-client/1.0"}
        if api_key:
            self._headers["Authorization"] = f"Bearer {api_key}"
        self._timeout = timeout_seconds
        self._max_tokens = max_tokens
        self._reasoning_effort = reasoning_effort

    def complete(self, *, system: str, user: str, schema: dict[str, Any]) -> str:
        body: dict[str, Any] = {
            "model": self.name,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,  # the same question gets the same answer
            "max_tokens": self._max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
        }
        if self._reasoning_effort:
            body["reasoning_effort"] = self._reasoning_effort
        request = urllib.request.Request(  # noqa: S310 - checked in __init__
            self._url,
            data=json.dumps(body).encode(),
            headers={**self._headers, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:  # noqa: S310
                reply = json.load(response)
            return str(reply["choices"][0]["message"]["content"] or "")
        except urllib.error.HTTPError as error:
            if error.code == 429:
                wait = error.headers.get("Retry-After", "")
                raise ModelBusy(
                    "The model server is at its limit", int(wait) if wait.isdecimal() else None
                ) from error
            # The body can repeat the prompt, so only the status goes into the message.
            raise ModelUnavailable(f"The model server answered {error.code}") from error
        except TimeoutError as error:
            raise ModelTooSlow(f"No reply within {self._timeout:g} seconds") from error
        except (OSError, http.client.HTTPException, ValueError, LookupError, TypeError) as error:
            raise ModelUnavailable(f"No usable reply from the model server: {error!r}") from error

    def is_ready(self) -> bool:
        """Whether the server has a model loaded. Quick, so a page can ask often."""
        request = urllib.request.Request(  # noqa: S310 - checked in __init__
            self._models_url, headers=self._headers
        )
        try:
            with urllib.request.urlopen(request, timeout=2):  # noqa: S310
                return True
        except (OSError, http.client.HTTPException):
            return False
