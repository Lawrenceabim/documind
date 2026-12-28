"""Talks to a language model through the OpenAI-style chat API.

llama.cpp, Ollama, vLLM and most hosted providers all offer this API, so changing the
model is a change of settings, not of code.
"""

import http.client
import json
import urllib.error
import urllib.request
from typing import Any

from .answering import ModelUnavailable


class OpenAiCompatibleModel:
    def __init__(
        self, *, base_url: str, name: str, api_key: str = "", timeout_seconds: float = 180
    ) -> None:
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("The address of the language model must start with http(s)://")
        self.name = name
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._models_url = base_url.rstrip("/") + "/models"
        self._api_key = api_key
        self._timeout = timeout_seconds

    def complete(self, *, system: str, user: str, schema: dict[str, Any]) -> str:
        body = {
            "model": self.name,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,  # the same question gets the same answer
            "max_tokens": 800,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
        }
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        request = urllib.request.Request(  # noqa: S310 - checked in __init__
            self._url, data=json.dumps(body).encode(), headers=headers
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:  # noqa: S310
                reply = json.load(response)
            return str(reply["choices"][0]["message"]["content"] or "")
        except urllib.error.HTTPError as error:
            # The body can repeat the prompt, so only the status goes into the message.
            raise ModelUnavailable(f"The model server answered {error.code}") from error
        except (OSError, http.client.HTTPException, ValueError, LookupError, TypeError) as error:
            raise ModelUnavailable(f"No usable reply from the model server: {error!r}") from error

    def is_ready(self) -> bool:
        """Whether the server has a model loaded. Quick, so a page can ask often."""
        request = urllib.request.Request(  # noqa: S310 - checked in __init__
            self._models_url,
            headers={"Authorization": f"Bearer {self._api_key}"} if self._api_key else {},
        )
        try:
            with urllib.request.urlopen(request, timeout=2):  # noqa: S310
                return True
        except (OSError, http.client.HTTPException):
            return False
