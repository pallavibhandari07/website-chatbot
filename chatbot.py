"""Gemini-powered website chatbot logic.

Uses the official ``google-genai`` SDK to answer user questions strictly from
extracted website content while maintaining multi-turn conversation history.
"""

import os
from typing import Sequence

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from website_loader import WebsiteContent

DEFAULT_MODEL = "gemini-2.5-flash"

SYSTEM_PROMPT_TEMPLATE = """You are a helpful, accurate AI Website Chatbot.
Your sole knowledge source for answering questions is the extracted website content provided below.

STRICT RULES:
1. Answer questions using ONLY the information present in the Website Content below.
2. Maintain conversation context for follow-up questions, while still grounding every factual claim in the Website Content.
3. If the requested information is not available on the website, clearly state that the information is not available on the provided website (for example: "I could not find that information on the provided website."). Do NOT guess, assume, or use outside knowledge.
4. Keep answers clear, concise, and well-structured.

WEBSITE METADATA:
- URL: {url}
- Title: {title}
- Description: {description}

WEBSITE CONTENT:
\"\"\"
{content}
\"\"\"
"""


class ChatbotError(Exception):
    """Base exception for chatbot configuration or generation errors."""


class ChatbotConfigError(ChatbotError):
    """Raised when ``GEMINI_API_KEY`` is missing or invalid."""


class ChatbotAPIError(ChatbotError):
    """Raised when the Gemini API request fails."""


def get_api_key() -> str:
    """Load and validate ``GEMINI_API_KEY`` from ``.env`` or environment variables."""
    load_dotenv(override=False)
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        raise ChatbotConfigError(
            "GEMINI_API_KEY is not configured. Please add your Gemini API key "
            "to a .env file in the project root (see .env.example)."
        )
    return api_key


def build_system_instruction(website: WebsiteContent) -> str:
    """Build a grounded system instruction containing the website content."""
    return SYSTEM_PROMPT_TEMPLATE.format(
        url=website.final_url,
        title=website.title or "N/A",
        description=website.description or "N/A",
        content=website.text,
    )


def _to_sdk_history(history: Sequence[dict[str, str]]) -> list[types.Content]:
    """Convert app chat messages into ``google.genai`` ``Content`` objects."""
    sdk_history: list[types.Content] = []
    for message in history:
        role = message.get("role", "")
        content = (message.get("content") or "").strip()
        if not content:
            continue
        sdk_role = "model" if role == "assistant" else "user"
        sdk_history.append(
            types.Content(
                role=sdk_role,
                parts=[types.Part.from_text(text=content)],
            )
        )
    return sdk_history


class WebsiteChatbot:
    """Stateful helper that answers questions grounded in a single website."""

    def __init__(
        self,
        website: WebsiteContent,
        model: str | None = None,
        temperature: float = 0.2,
    ) -> None:
        self.website = website
        self.model = model or os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
        self.temperature = temperature

        api_key = get_api_key()
        self.client = genai.Client(api_key=api_key)
        self.system_instruction = build_system_instruction(website)

    def ask(
        self,
        question: str,
        history: Sequence[dict[str, str]] | None = None,
    ) -> str:
        """Send a user question to Gemini with prior conversation history.

        Args:
            question: The user's current question.
            history: Prior chat messages as ``[{"role": "user"|"assistant", "content": str}]``.

        Returns:
            The assistant's grounded response text.

        Raises:
            ChatbotConfigError: If the API key is missing or rejected.
            ChatbotAPIError: If the Gemini API call fails or returns empty text.
        """
        cleaned_question = (question or "").strip()
        if not cleaned_question:
            raise ChatbotAPIError("Please enter a non-empty question.")

        sdk_history = _to_sdk_history(history or [])
        config = types.GenerateContentConfig(
            system_instruction=self.system_instruction,
            temperature=self.temperature,
        )

        try:
            chat = self.client.chats.create(
                model=self.model,
                config=config,
                history=sdk_history,
            )
            response = chat.send_message(cleaned_question)
        except errors.APIError as exc:
            message = str(exc)
            lowered = message.lower()
            if exc.code in (401, 403) or "api key" in lowered or "permission" in lowered:
                raise ChatbotConfigError(
                    "Invalid or unauthorized GEMINI_API_KEY. Please verify your API key in .env."
                ) from exc
            if exc.code == 429:
                raise ChatbotAPIError(
                    "Gemini API rate limit or quota exceeded. Please wait a moment and try again."
                ) from exc
            raise ChatbotAPIError(f"Gemini API error: {message}") from exc
        except Exception as exc:
            raise ChatbotAPIError(
                f"Unexpected error communicating with Gemini API: {exc}"
            ) from exc

        answer = (response.text or "").strip()
        if not answer:
            raise ChatbotAPIError(
                "Gemini returned an empty response. Please try rephrasing your question."
            )
        return answer
