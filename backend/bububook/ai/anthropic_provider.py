"""Anthropic provider (official `anthropic` SDK, Messages API).

The model name always comes from `BUBU_AI_MODEL`; none is hard-coded. The answer format
is asked for in the prompt and checked with Pydantic afterwards, so any chat model the
user picks will do.
"""

import anthropic

from bububook.ai.base import AIConfigError, AIError, JsonChatProvider

REQUEST_TIMEOUT_SECONDS = 120.0
# Set here and not left to the SDK's default: an import waits for this call (and
# holds the import lock), so the longest wait is known: two tries of 120 seconds.
MAX_RETRIES = 1
# Room for 50 result rows plus the thinking some models do before they answer.
MAX_OUTPUT_TOKENS = 16000


class AnthropicProvider(JsonChatProvider):
    name = "anthropic"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        client: anthropic.Anthropic | None = None,
    ) -> None:
        if not model.strip():
            raise AIConfigError(
                "BUBU_AI_MODEL masih kosong. Isi dengan nama model Anthropic yang ingin "
                "dipakai, atau setel BUBU_AI_PROVIDER=none."
            )
        if client is None and not api_key.strip():
            raise AIConfigError(
                "ANTHROPIC_API_KEY masih kosong. Isi kunci API Anthropic, atau setel "
                "BUBU_AI_PROVIDER=none."
            )
        self._model = model.strip()
        self._client = client or anthropic.Anthropic(
            api_key=api_key.strip(),
            timeout=REQUEST_TIMEOUT_SECONDS,
            max_retries=MAX_RETRIES,
        )

    def complete(self, system: str, user: str) -> str:
        try:
            message = self._client.messages.create(
                model=self._model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise AIError("Kunci API Anthropic ditolak. Periksa ANTHROPIC_API_KEY.") from exc
        except anthropic.NotFoundError as exc:
            raise AIError("Model AI tidak ditemukan. Periksa BUBU_AI_MODEL.") from exc
        except anthropic.RateLimitError as exc:
            raise AIError("Batas pemakaian Anthropic tercapai. Coba lagi nanti.") from exc
        except anthropic.APIStatusError as exc:
            raise AIError(f"Anthropic menolak permintaan (HTTP {exc.status_code}).") from exc
        except anthropic.APIConnectionError as exc:
            raise AIError("Tidak bisa terhubung ke Anthropic. Periksa koneksi internet.") from exc
        if message.stop_reason == "refusal":
            raise AIError("AI menolak menjawab permintaan ini.")
        if message.stop_reason == "max_tokens":
            raise AIError("Jawaban AI terpotong sebelum selesai.")
        return "".join(block.text for block in message.content if block.type == "text")
