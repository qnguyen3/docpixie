"""
OpenRouter provider for raw API operations.

This module provides an implementation of the `BaseProvider` for the OpenRouter
service. It utilizes the OpenAI client library to interact with the OpenRouter
API endpoint, which allows for access to a wide variety of language and vision
models from different providers.
"""

import logging
from typing import List, Dict, Any

from .base import BaseProvider, ProviderError
from ..core.config import DocPixieConfig

logger = logging.getLogger(__name__)


class OpenRouterProvider(BaseProvider):
    """
    An AI provider for interacting with the OpenRouter API.

    This class leverages the `openai` library to communicate with the OpenRouter
    API, which acts as a gateway to numerous AI models. It supports both text
    and multimodal messages and includes cost tracking for OpenRouter's usage
    reporting.

    Attributes:
        client: An instance of the `openai.AsyncOpenAI` client configured for
            the OpenRouter API.
        model: The specific model to be used for API calls, as specified in
            the OpenRouter model registry.
    """

    def __init__(self, config: DocPixieConfig):
        """
        Initializes the OpenRouterProvider.

        Args:
            config: The DocPixie configuration object.

        Raises:
            ValueError: If the OpenRouter API key is not provided.
            ImportError: If the `openai` library is not installed.
        """
        super().__init__(config)

        if not config.openrouter_api_key:
            raise ValueError("OpenRouter API key is required")

        try:
            from openai import AsyncOpenAI
            self.client = AsyncOpenAI(
                api_key=config.openrouter_api_key,
                base_url="https://openrouter.ai/api/v1"
            )
        except ImportError:
            raise ImportError("OpenAI library not found. Install with: pip install openai")

        self.model = config.vision_model

    async def process_text_messages(
        self,
        messages: List[Dict[str, Any]],
        max_tokens: int = 300,
        temperature: float = 0.3
    ) -> str:
        """
        Processes text-only messages through the OpenRouter API.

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
            response = await self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                extra_body={
                    "usage": {"include": True},
                },
            )

            result = response.choices[0].message.content.strip()
            logger.debug(f"OpenRouter text response: {result[:50]}...")

            if hasattr(response, 'usage') and response.usage and hasattr(response.usage, 'total_cost'):
                self.last_api_cost = response.usage.total_cost
                self.total_cost += response.usage.total_cost
                logger.debug(f"OpenRouter API cost: ${response.usage.total_cost}")
            else:
                self.last_api_cost = None

            return result

        except Exception as e:
            logger.error(f"OpenRouter text processing failed: {e}")
            raise ProviderError(f"Text processing failed: {e}", "openrouter")

    async def process_multimodal_messages(
        self,
        messages: List[Dict[str, Any]],
        max_tokens: int = 300,
        temperature: float = 0.3
    ) -> str:
        """
        Processes multimodal messages through the OpenRouter API.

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
            processed_messages = self._prepare_openai_messages(messages)

            response = await self.client.chat.completions.create(
                model=self.model,
                messages=processed_messages,
                max_tokens=max_tokens,
                temperature=temperature,
                extra_body={
                    "usage": {"include": True},
                },
            )

            result = response.choices[0].message.content.strip()
            logger.debug(f"OpenRouter multimodal response: {result[:50]}...")

            if hasattr(response, 'usage') and response.usage and hasattr(response.usage, 'total_cost'):
                self.last_api_cost = response.usage.total_cost
                self.total_cost += response.usage.total_cost
                logger.debug(f"OpenRouter API cost: ${response.usage.total_cost}")
            else:
                self.last_api_cost = None

            return result

        except Exception as e:
            logger.error(f"OpenRouter multimodal processing failed: {e}")
            raise ProviderError(f"Multimodal processing failed: {e}", "openrouter")

    def _prepare_openai_messages(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Prepares messages for the OpenRouter API.

        This method converts image paths to the data URL format, which is
        compatible with OpenAI's API and, by extension, OpenRouter.

        Args:
            messages: The list of message dictionaries.

        Returns:
            A new list of messages formatted for the API.
        """
        processed_messages = []

        for message in messages:
            if message["role"] == "user" and isinstance(message["content"], list):
                processed_content = []

                for content_item in message["content"]:
                    if content_item["type"] == "text":
                        processed_content.append(content_item)
                    elif content_item["type"] == "image_path":
                        image_path = content_item["image_path"]
                        if self._validate_image_path(image_path):
                            image_data_url = self._create_image_data_url(image_path)
                            processed_content.append({
                                "type": "image_url",
                                "image_url": {
                                    "url": image_data_url,
                                    "detail": content_item.get("detail", "high")
                                }
                            })
                        else:
                            logger.warning(f"Skipping invalid image path: {image_path}")
                    else:
                        processed_content.append(content_item)

                processed_messages.append({
                    "role": message["role"],
                    "content": processed_content
                })
            else:
                processed_messages.append(message)

        return processed_messages
