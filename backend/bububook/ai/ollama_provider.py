"""Ollama provider: a model the user runs themselves, reached over Ollama's HTTP API."""

from typing import Any

import httpx2

from bububook.ai.base import AIConfigError, AIError, JsonChatProvider

REQUEST_TIMEOUT_SECONDS = 300.0  # a local model on a laptop is slow


class OllamaProvider(JsonChatProvider):
    name = "ollama"

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        if not model.strip():
            raise AIConfigError(
                "BUBU_AI_MODEL masih kosong. Isi dengan nama model Ollama yang sudah "
                "diunduh, atau setel BUBU_AI_PROVIDER=none."
            )
        if not base_url.strip().startswith(("http://", "https://")):
            raise AIConfigError("OLLAMA_BASE_URL harus diawali http:// atau https://.")
        self._model = model.strip()
        self._client = httpx2.Client(
            base_url=base_url.strip().rstrip("/"),
            timeout=REQUEST_TIMEOUT_SECONDS,
            transport=transport,
        )

    def complete(self, system: str, user: str) -> str:
        body: dict[str, Any] = {
            "model": self._model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            response = self._client.post("/api/chat", json=body)
        except httpx2.HTTPError as exc:
            raise AIError(
                "Tidak bisa terhubung ke Ollama. Pastikan Ollama berjalan dan "
                "OLLAMA_BASE_URL benar."
            ) from exc
        if response.status_code == 404:
            raise AIError("Model Ollama tidak ditemukan. Periksa BUBU_AI_MODEL.")
        if response.status_code >= 400:
            raise AIError(f"Ollama menolak permintaan (HTTP {response.status_code}).")
        try:
            content = response.json()["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise AIError("Ollama mengembalikan jawaban yang tidak bisa dipakai.") from exc
        if not isinstance(content, str):
            raise AIError("Ollama mengembalikan jawaban yang tidak bisa dipakai.")
        return content
