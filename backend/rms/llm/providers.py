import logging
import re
import time
from dataclasses import dataclass

import requests
from openai import AzureOpenAI, OpenAI

from rms.config import Settings

logger = logging.getLogger(__name__)

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
OPENROUTER_FREE_ROUTER = "openrouter/free"


class LLMNotConfiguredError(RuntimeError):
    pass


class LLMUnavailableError(RuntimeError):
    pass


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    seconds: float


class ChatLLM:
    """OpenAI-compatible chat client that falls back across models in order."""

    def __init__(self, provider: str, client, models: list[str], max_tokens: int, rate_limit_wait: float):
        self.provider = provider
        self.models = models
        self._client = client
        self._max_tokens = max_tokens
        self._rate_limit_wait = rate_limit_wait

    def complete(self, prompt: str) -> LLMResult:
        errors = []
        for model_id in self.models:
            for attempt in range(2):
                try:
                    started = time.perf_counter()
                    response = self._client.chat.completions.create(
                        model=model_id,
                        messages=[{"role": "user", "content": prompt}],
                        temperature=0,
                        max_tokens=self._max_tokens,
                    )
                    if not response.choices:
                        errors.append(f"{model_id}: no choices returned")
                        break
                    text = THINK_BLOCK.sub("", response.choices[0].message.content or "").strip()
                    if text:
                        return LLMResult(
                            text=text,
                            provider=self.provider,
                            model=getattr(response, "model", None) or model_id,
                            seconds=round(time.perf_counter() - started, 2),
                        )
                    errors.append(f"{model_id}: empty answer")
                    # Routers pick a different model per call, and reasoning models sometimes return no content.
                    if attempt == 0:
                        continue
                    break
                except Exception as exc:
                    errors.append(f"{model_id}: {type(exc).__name__}: {str(exc)[:120]}")
                    if getattr(exc, "status_code", None) == 429 and attempt == 0:
                        time.sleep(self._rate_limit_wait)
                        continue
                    break
        logger.warning("All %s models failed: %s", self.provider, errors)
        raise LLMUnavailableError(_explain(self.provider, errors))


def _explain(provider: str, errors: list[str]) -> str:
    joined = " | ".join(errors)
    lowered = joined.lower()
    if "authenticationerror" in lowered or "401" in lowered:
        hint = f"{provider} rejected the API key. Check it on the Settings page."
    elif "data policy" in lowered or "guardrail" in lowered:
        hint = ("OpenRouter blocks free models under your account's privacy settings. Allow free-model "
                "providers at https://openrouter.ai/settings/privacy, then try again.")
    elif "ratelimit" in lowered or "429" in lowered:
        hint = f"{provider} free models are rate-limited right now. Wait a minute and try again."
    else:
        hint = f"{provider} could not answer."
    return f"{hint} Details: {joined}"


class FallbackLLM:
    """Tries each configured provider in order, so one busy free tier doesn't stop Q&A."""

    def __init__(self, providers: list[ChatLLM]):
        self.providers = providers

    @property
    def provider(self) -> str:
        return " → ".join(p.provider for p in self.providers)

    def complete(self, prompt: str) -> LLMResult:
        failures = []
        for llm in self.providers:
            try:
                return llm.complete(prompt)
            except LLMUnavailableError as exc:
                failures.append(str(exc))
        raise LLMUnavailableError(" || ".join(failures))


EXTRA_FREE_MODELS = 4


def _free_openrouter_models(preferred: list[str]) -> list[str]:
    try:
        live = requests.get("https://openrouter.ai/api/v1/models", timeout=30).json()["data"]
        free = [m for m in live if m["id"].endswith(":free")]
        free_ids = {m["id"] for m in free}
        models = [m for m in preferred if m in free_ids]
        # Free models are rate-limited per model, so a few more large-context ones make good fallbacks.
        extras = sorted((m for m in free if m["id"] not in models), key=lambda m: m.get("context_length") or 0, reverse=True)
        models += [m["id"] for m in extras[:EXTRA_FREE_MODELS]]
    except Exception as exc:
        logger.warning("Could not read the OpenRouter model list (%s); using the free router only.", exc)
        models = []
    return [*models, OPENROUTER_FREE_ROUTER]


PROVIDER_ORDER = ("openrouter", "groq", "azure_openai")


def build_llm(settings: Settings) -> FallbackLLM:
    primary = settings.llm_provider.lower()
    providers = [_build_provider(primary, settings)]
    for name in PROVIDER_ORDER:
        if name == primary or not llm_key_present(settings, name):
            continue
        try:
            providers.append(_build_provider(name, settings))
        except Exception as exc:
            logger.warning("Fallback LLM provider %s unavailable: %s", name, exc)
    logger.info("LLM providers in order: %s", [f"{p.provider}: {p.models}" for p in providers])
    return FallbackLLM(providers)


def _build_provider(provider: str, settings: Settings) -> ChatLLM:
    if provider == "openrouter":
        if not settings.openrouter_api_key:
            raise LLMNotConfiguredError("No OpenRouter API key yet. Add it on the Settings page.")
        client = OpenAI(
            api_key=settings.openrouter_api_key,
            base_url="https://openrouter.ai/api/v1",
            timeout=90,
            max_retries=0,
            default_headers={"X-Title": "Recruitment Management System"},
        )
        return ChatLLM("OpenRouter", client, _free_openrouter_models(settings.openrouter_models), settings.llm_max_tokens, 5)

    if provider == "groq":
        if not settings.groq_api_key:
            raise LLMNotConfiguredError("No Groq API key yet. Add it on the Settings page.")
        client = OpenAI(api_key=settings.groq_api_key, base_url="https://api.groq.com/openai/v1", timeout=60, max_retries=0)
        available = {m.id for m in client.models.list().data}
        models = [m for m in settings.groq_models if m in available]
        if not models:
            raise LLMNotConfiguredError("None of GROQ_MODELS is currently offered by Groq: " + ", ".join(sorted(available)))
        return ChatLLM("Groq", client, models, settings.llm_max_tokens, 3)

    if provider == "azure_openai":
        if not (settings.azure_openai_endpoint and settings.azure_openai_api_key and settings.azure_openai_deployment):
            raise LLMNotConfiguredError(
                "Set AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY and AZURE_OPENAI_DEPLOYMENT in backend/.env."
            )
        client = AzureOpenAI(
            azure_endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key,
            api_version=settings.azure_openai_api_version,
            timeout=60,
            max_retries=0,
        )
        return ChatLLM("Azure OpenAI", client, [settings.azure_openai_deployment], settings.llm_max_tokens, 3)

    raise LLMNotConfiguredError(f"Unknown LLM provider '{provider}'. Use openrouter, groq or azure_openai.")


def llm_key_present(settings: Settings, provider: str | None = None) -> bool:
    provider = (provider or settings.llm_provider).lower()
    return bool({
        "openrouter": settings.openrouter_api_key,
        "groq": settings.groq_api_key,
        "azure_openai": settings.azure_openai_api_key and settings.azure_openai_endpoint and settings.azure_openai_deployment,
    }.get(provider))
