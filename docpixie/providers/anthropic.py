"""
Anthropic Claude provider for raw API operations.

This module provides an implementation of the `BaseProvider` for the Anthropic
Claude family of models. It handles the specific request and response formats
for the Anthropic API, including the conversion of image data to base64 for
multimodal inputs.
"""

import logging
from typing import List, Dict, Any

from .base import BaseProvider, ProviderError
from ..core.config import DocPixieConfig

logger = logging.getLogger(__name__)


class AnthropicProvider(BaseProvider):
    """
    An AI provider for interacting with the Anthropic Claude API.

    This class implements the `BaseProvider` interface to send requests to the
    Anthropic API. It supports both text-only and multimodal (text and image)
    messages and handles the nuances of the Claude API, such as the special
    handling of system messages.

    Attributes:
        client: An instance of the `anthropic.AsyncAnthropic` client.
        model: The specific Anthropic model to be used for API calls.
    """

    def __init__(self, config: DocPixieConfig):
        """
        Initializes the AnthropicProvider.

        Args:
            config: The DocPixie configuration object.

        Raises:
            ValueError: If the Anthropic API key is not provided in the config.
            ImportError: If the `anthropic` library is not installed.
        """
        super().__init__(config)

        if not config.anthropic_api_key:
            raise ValueError("Anthropic API key is required")

        try:
            import anthropic
            self.client = anthropic.AsyncAnthropic(api_key=config.anthropic_api_key)
        except ImportError:
            raise ImportError("Anthropic library not found. Install with: pip install anthropic")

        self.model = config.vision_model

    async def process_text_messages(
        self,
        messages: List[Dict[str, Any]],
        max_tokens: int = 300,
        temperature: float = 0.3
    ) -> str:
        """
        Processes text-only messages through the Anthropic API.

        This method prepares the messages for the Claude API, including the
        special handling of system messages, and sends them to the API.

        Args:
            messages: A list of message dictionaries.
            max_tokens: The maximum number of tokens to generate.
            temperature: The sampling temperature.

        Returns:
            The text response from the API.

        Raises:
            ProviderError: If the API call fails.
        """
        try:
            claude_messages = self._prepare_claude_text_messages(messages)

            response = await self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=claude_messages
            )

            result = response.content[0].text.strip()
            logger.debug(f"Anthropic text response: {result[:50]}...")

            return result

        except Exception as e:
            logger.error(f"Anthropic text processing failed: {e}")
            raise ProviderError(f"Text processing failed: {e}", "anthropic")

    async def process_multimodal_messages(
        self,
        messages: List[Dict[str, Any]],
        max_tokens: int = 300,
        temperature: float = 0.3
    ) -> str:
        """
        Processes multimodal messages (text and images) through the Anthropic API.

        This method converts image paths to base64 encoded data and formats the
        messages for the Claude multimodal API.

        Args:
            messages: A list of message dictionaries, potentially including
                image paths.
            max_tokens: The maximum number of tokens to generate.
            temperature: The sampling temperature.

        Returns:
            The text response from the API.

        Raises:
            ProviderError: If the API call fails.
        """
        try:
            claude_messages = self._prepare_claude_multimodal_messages(messages)

            response = await self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=claude_messages
            )

            result = response.content[0].text.strip()
            logger.debug(f"Anthropic multimodal response: {result[:50]}...")

            return result

        except Exception as e:
            logger.error(f"Anthropic multimodal processing failed: {e}")
            raise ProviderError(f"Multimodal processing failed: {e}", "anthropic")

    def _prepare_claude_text_messages(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Prepares text-only messages for the Claude API.

        The Claude API handles system messages by prepending their content to
        the first user message. This method performs that transformation.

        Args:
            messages: The list of message dictionaries.

        Returns:
            A new list of messages formatted for the Claude API.
        """
        claude_messages = []

        for message in messages:
            if message["role"] == "system":
                continue
            else:
                claude_messages.append(message)

        system_content = next((msg["content"] for msg in messages if msg["role"] == "system"), None)

        if system_content and claude_messages and claude_messages[0]["role"] == "user":
            original_content = claude_messages[0]["content"]
            claude_messages[0]["content"] = f"{system_content}\n\n{original_content}"

        return claude_messages

    def _prepare_claude_multimodal_messages(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Prepares multimodal messages for the Claude API.

        This method converts image paths to base64 encoded data and handles the
        special formatting for system messages in multimodal requests.

        Args:
            messages: The list of message dictionaries.

        Returns:
            A new list of messages formatted for the Claude multimodal API.
        """
        claude_messages = []
        system_content = next((msg["content"] for msg in messages if msg["role"] == "system"), None)

        user_messages = [msg for msg in messages if msg["role"] != "system"]

        for i, message in enumerate(user_messages):
            if message["role"] == "user" and isinstance(message["content"], list):
                processed_content = []

                for content_item in message["content"]:
                    if content_item["type"] == "text":
                        processed_content.append(content_item)
                    elif content_item["type"] == "image_path":
                        image_path = content_item["image_path"]
                        if self._validate_image_path(image_path):
                            encoded_image = self._encode_image(image_path)
                            processed_content.append({
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/jpeg",
                                    "data": encoded_image
                                }
                            })
                        else:
                            logger.warning(f"Skipping invalid image path: {image_path}")
                    else:
                        processed_content.append(content_item)

                if system_content and i == 0:
                    processed_content.insert(0, {"type": "text", "text": system_content})

                claude_messages.append({
                    "role": message["role"],
                    "content": processed_content
                })
            else:
                claude_messages.append(message)

        return claude_messages