"""AI providers, tested with mocked HTTP responses only. No test reaches a real provider."""

import json
from collections.abc import Callable
from datetime import date
from typing import Any

import anthropic
import httpx2
import pytest

from bububook.ai import AIConfigError, AIError, build_provider
from bububook.ai.anthropic_provider import AnthropicProvider
from bububook.ai.base import (
    MAX_BATCH,
    AICategory,
    AIItem,
    AISuggestion,
    JsonChatProvider,
    parse_categorize_answer,
)
from bububook.ai.none_provider import NoneProvider
from bububook.ai.ollama_provider import OllamaProvider
from bububook.ai.privacy import mask_description, mask_statement_line
from bububook.core.settings import Settings
from bububook.models.enums import CategoryKind, Scope

MODEL = "model-pilihan-pengguna"
CATEGORIES = [
    AICategory(1, "Makanan & Minuman > Jajan & Kopi", CategoryKind.EXPENSE),
    AICategory(2, "Gaji", CategoryKind.INCOME),
    AICategory(3, "Tarik Tunai", CategoryKind.TRANSFER),
]
ITEMS = [
    AIItem(1, date(2026, 2, 2), -25_000, "KOPI CONTOH 1234567890123456 QR"),
    AIItem(2, date(2026, 2, 1), 5_000_000, "GAJI CONTOH PT  MAJU"),
]
GOOD_ANSWER = json.dumps(
    {
        "results": [
            {"id": 1, "category_id": 1, "scope": None, "confidence": 0.9},
            {"id": 2, "category_id": 2, "scope": "bisnis", "confidence": 1},
        ]
    }
)
EXPECTED = [
    AISuggestion(1, 1, None, 0.9),
    AISuggestion(2, 2, Scope.BISNIS, 1.0),
]

Handler = Callable[[httpx2.Request], httpx2.Response]


def _anthropic_message(text: str, stop_reason: str = "end_turn") -> dict[str, Any]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": MODEL,
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 10, "output_tokens": 10},
    }


def _anthropic(handler: Handler) -> AnthropicProvider:
    client = anthropic.Anthropic(
        api_key="test-key",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
    )
    return AnthropicProvider(api_key="", model=MODEL, client=client)


def _ollama(handler: Handler) -> OllamaProvider:
    return OllamaProvider(
        base_url="http://ollama.test:11434/", model=MODEL, transport=httpx2.MockTransport(handler)
    )


def _recording(response: httpx2.Response) -> tuple[list[httpx2.Request], Handler]:
    seen: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return response

    return seen, handler


# --- choosing the provider ----------------------------------------------------------------


def _settings(**values: Any) -> Settings:
    return Settings(_env_file=None, **values)


def test_none_is_the_default_and_does_nothing() -> None:
    provider = build_provider(_settings())
    assert isinstance(provider, NoneProvider)
    assert provider.enabled is False
    assert provider.categorize(ITEMS, CATEGORIES) == []
    with pytest.raises(AIError):
        provider.extract_transactions(["01/02/2026 Kopi 25.000"])


@pytest.mark.parametrize("provider", ["anthropic", "ollama"])
def test_a_provider_without_a_model_name_fails_with_a_clear_message(provider: str) -> None:
    with pytest.raises(AIConfigError) as excinfo:
        build_provider(_settings(ai_provider=provider, anthropic_api_key="test-key"))
    assert "BUBU_AI_MODEL" in excinfo.value.message


def test_anthropic_without_a_key_fails_with_a_clear_message() -> None:
    with pytest.raises(AIConfigError) as excinfo:
        build_provider(_settings(ai_provider="anthropic", ai_model=MODEL))
    assert "ANTHROPIC_API_KEY" in excinfo.value.message


def test_ollama_needs_an_http_address() -> None:
    with pytest.raises(AIConfigError):
        build_provider(_settings(ai_provider="ollama", ai_model=MODEL, ollama_base_url="x"))


def test_configured_providers_are_built_without_any_request() -> None:
    hosted = build_provider(
        _settings(ai_provider="anthropic", ai_model=MODEL, anthropic_api_key="test-key")
    )
    local = build_provider(_settings(ai_provider="ollama", ai_model=MODEL))
    assert (hosted.name, hosted.enabled) == ("anthropic", True)
    assert (local.name, local.enabled) == ("ollama", True)


def test_no_model_name_is_hard_coded() -> None:
    from pathlib import Path

    import bububook.ai as package

    for path in Path(package.__file__).parent.glob("*.py"):
        assert "claude-" not in path.read_text(encoding="utf-8"), path.name


# --- Anthropic ----------------------------------------------------------------------------


def test_anthropic_categorize_sends_only_date_amount_and_masked_description() -> None:
    seen, handler = _recording(httpx2.Response(200, json=_anthropic_message(GOOD_ANSWER)))
    assert _anthropic(handler).categorize(ITEMS, CATEGORIES) == EXPECTED

    assert len(seen) == 1
    assert seen[0].url.path == "/v1/messages"
    body = json.loads(seen[0].content)
    assert body["model"] == MODEL
    assert set(body) == {"model", "max_tokens", "system", "messages"}
    assert [message["role"] for message in body["messages"]] == ["user"]
    payload = json.loads(body["messages"][0]["content"])
    assert payload["transactions"] == [
        {
            "id": 1,
            "date": "2026-02-02",
            "amount": -25000,
            "description": "KOPI CONTOH ************3456 QR",
        },
        {"id": 2, "date": "2026-02-01", "amount": 5000000, "description": "GAJI CONTOH PT MAJU"},
    ]
    assert payload["categories"][0] == {
        "id": 1,
        "name": "Makanan & Minuman > Jajan & Kopi",
        "kind": "expense",
    }
    assert "1234567890123456" not in seen[0].content.decode()


def test_anthropic_accepts_an_answer_wrapped_in_a_code_fence() -> None:
    fenced = f"Berikut hasilnya:\n```json\n{GOOD_ANSWER}\n```"
    _, handler = _recording(httpx2.Response(200, json=_anthropic_message(fenced)))
    assert _anthropic(handler).categorize(ITEMS, CATEGORIES) == EXPECTED


@pytest.mark.parametrize(
    ("status", "error_type", "expected"),
    [
        (401, "authentication_error", "ANTHROPIC_API_KEY"),
        (403, "permission_error", "ANTHROPIC_API_KEY"),
        (404, "not_found_error", "BUBU_AI_MODEL"),
        (429, "rate_limit_error", "Batas pemakaian"),
        (500, "api_error", "HTTP 500"),
        (400, "invalid_request_error", "HTTP 400"),
    ],
)
def test_anthropic_http_errors_become_clear_messages(
    status: int, error_type: str, expected: str
) -> None:
    secret = "isi-rahasia-dari-server"
    error = {"type": "error", "error": {"type": error_type, "message": secret}}
    _, handler = _recording(httpx2.Response(status, json=error))
    with pytest.raises(AIError) as excinfo:
        _anthropic(handler).categorize(ITEMS, CATEGORIES)
    assert expected in excinfo.value.message
    assert secret not in excinfo.value.message


def test_anthropic_connection_error() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("tidak ada jaringan", request=request)

    with pytest.raises(AIError) as excinfo:
        _anthropic(handler).categorize(ITEMS, CATEGORIES)
    assert "Tidak bisa terhubung" in excinfo.value.message


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_anthropic_refusal_and_cut_off_answers_are_errors(stop_reason: str) -> None:
    message = _anthropic_message(GOOD_ANSWER, stop_reason)
    _, handler = _recording(httpx2.Response(200, json=message))
    with pytest.raises(AIError):
        _anthropic(handler).categorize(ITEMS, CATEGORIES)


def test_anthropic_extracts_transactions_from_masked_lines() -> None:
    answer = '{"transactions": [{"date": "2026-02-02", "amount": -25000, "description": "Kopi"}]}'
    seen, handler = _recording(httpx2.Response(200, json=_anthropic_message(answer)))
    lines = ["02/02 Kopi   Contoh 1234567890 25.000 DB"]
    assert _anthropic(handler).extract_transactions(lines, 2026) == answer
    sent = json.loads(seen[0].content)["messages"][0]["content"]
    assert sent == "When a date has no year, use 2026.\n\n02/02 Kopi   Contoh ******7890 25.000 DB"


# --- Ollama -------------------------------------------------------------------------------


def test_ollama_categorize_uses_the_chat_endpoint_with_masked_data() -> None:
    reply = {"model": MODEL, "message": {"role": "assistant", "content": GOOD_ANSWER}}
    seen, handler = _recording(httpx2.Response(200, json=reply))
    assert _ollama(handler).categorize(ITEMS, CATEGORIES) == EXPECTED

    assert str(seen[0].url) == "http://ollama.test:11434/api/chat"
    body = json.loads(seen[0].content)
    assert body["model"] == MODEL
    assert body["stream"] is False
    assert body["format"] == "json"
    assert [message["role"] for message in body["messages"]] == ["system", "user"]
    assert "1234567890123456" not in seen[0].content.decode()
    assert "************3456" in body["messages"][1]["content"]


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (httpx2.Response(404, json={"error": "model not found"}), "BUBU_AI_MODEL"),
        (httpx2.Response(500, text="boom"), "HTTP 500"),
        (httpx2.Response(200, text="bukan json"), "tidak bisa dipakai"),
        (httpx2.Response(200, json={"message": {"content": 5}}), "tidak bisa dipakai"),
        (httpx2.Response(200, json={"message": {"content": "{}"}}), "tidak bisa dipakai"),
    ],
)
def test_ollama_bad_responses_become_clear_messages(
    response: httpx2.Response, expected: str
) -> None:
    _, handler = _recording(response)
    with pytest.raises(AIError) as excinfo:
        _ollama(handler).categorize(ITEMS, CATEGORIES)
    assert expected in excinfo.value.message


def test_ollama_that_is_not_running() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused", request=request)

    with pytest.raises(AIError) as excinfo:
        _ollama(handler).categorize(ITEMS, CATEGORIES)
    assert "Ollama" in excinfo.value.message


def test_ollama_extracts_transactions() -> None:
    answer = '{"transactions": []}'
    seen, handler = _recording(httpx2.Response(200, json={"message": {"content": answer}}))
    assert _ollama(handler).extract_transactions(["01/02/2026 Kopi 25.000"]) == answer
    assert json.loads(seen[0].content)["messages"][1]["content"] == "01/02/2026 Kopi 25.000"


# --- shared behavior ----------------------------------------------------------------------


class _Scripted(JsonChatProvider):
    def __init__(self, answer: str) -> None:
        self.answer = answer
        self.calls = 0

    def complete(self, system: str, user: str) -> str:
        self.calls += 1
        return self.answer


def test_at_most_fifty_transactions_per_call() -> None:
    provider = _Scripted(GOOD_ANSWER)
    too_many = [AIItem(n, date(2026, 2, 1), -1000, "x") for n in range(1, MAX_BATCH + 2)]
    with pytest.raises(ValueError, match="at most 50"):
        provider.categorize(too_many, CATEGORIES)
    with pytest.raises(ValueError, match="at most 50"):
        provider.extract_transactions(["01/02/2026 x 1.000"] * (MAX_BATCH + 1))
    assert provider.calls == 0


def test_nothing_to_do_means_no_call() -> None:
    provider = _Scripted(GOOD_ANSWER)
    assert provider.categorize([], CATEGORIES) == []
    assert provider.categorize(ITEMS, []) == []
    assert provider.extract_transactions([]) == '{"transactions": []}'
    assert provider.calls == 0


@pytest.mark.parametrize(
    "answer",
    [
        "maaf, tidak bisa",
        "{}",
        '{"results": "semua"}',
        '{"results": [{"id": "1", "category_id": 1, "confidence": 0.5}]}',
        '{"results": [{"id": 1, "category_id": 1, "confidence": 2}]}',
        '{"results": [{"id": 1, "category_id": 1, "confidence": 0.5, "note": "x"}]}',
        '{"results": [{"id": 1, "category_id": 1, "scope": "kantor", "confidence": 0.5}]}',
        '{"results": [], "extra": 1}',
    ],
)
def test_an_answer_that_is_not_the_agreed_json_is_rejected(answer: str) -> None:
    with pytest.raises(AIError):
        parse_categorize_answer(answer, ITEMS, CATEGORIES)


def test_wrong_rows_in_an_answer_are_dropped_one_by_one() -> None:
    answer = json.dumps(
        {
            "results": [
                {"id": 99, "category_id": 1, "confidence": 0.9},  # not a transaction we sent
                {"id": 1, "category_id": 77, "confidence": 0.9},  # not a category we sent
                {"id": 1, "category_id": 2, "confidence": 0.9},  # income category, money out
                {"id": 1, "category_id": 3, "confidence": 0.4},  # transfer fits both ways
                {"id": 1, "category_id": 1, "confidence": 0.9},  # the same transaction again
                {"id": 2, "category_id": 1, "confidence": 0.9},  # expense category, money in
            ]
        }
    )
    assert parse_categorize_answer(answer, ITEMS, CATEGORIES) == [AISuggestion(1, 3, None, 0.4)]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("TRSF 1234567890 BUDI", "TRSF ******7890 BUDI"),
        ("KARTU 1234 5678 9012 3456", "KARTU **** **** **** 3456"),
        ("REK 123-456-7890", "REK ***-***-7890"),
        ("HP 0812.3456.7890", "HP ****.****.7890"),
        ("KOPI  CONTOH\n QR 12345", "KOPI CONTOH QR 12345"),
        ("", ""),
    ],
)
def test_mask_description(text: str, expected: str) -> None:
    assert mask_description(text) == expected


def test_mask_description_is_bounded() -> None:
    assert len(mask_description("kopi " * 500)) == 200


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("03/02 TRSF 123-456-7890 100.000,00", "03/02 TRSF ***-***-7890 100.000,00"),
        ("HP 0812.3456.7890 12-11-2026", "HP ****.****.7890 12-11-2026"),
        ("Setor 1.250.000.000,00", "Setor 1.250.000.000,00"),
        ("Setor 1,250,000,000.00", "Setor 1,250,000,000.00"),
        ("2026-02-02 jumlah 1250000", "2026-02-02 jumlah 1250000"),
        ("Rek 12345678 kode 1234567", "Rek ****5678 kode 1234567"),
    ],
)
def test_mask_statement_line_keeps_dates_and_amounts(text: str, expected: str) -> None:
    assert mask_statement_line(text) == expected
