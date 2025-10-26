"""
OpenAI GPT-4V provider for raw API operations.

This module provides an implementation of the `BaseProvider` for the OpenAI
GPT-4V model. It handles the specific request and response formats for the
OpenAI API, including the conversion of image data to data URLs for multimodal
inputs.
"""

import logging
from typing import List, Dict, Any

from .base import BaseProvider, ProviderError
from ..core.config import DocPixieConfig

logger = logging.getLogger(__name__)


class OpenAIProvider(BaseProvider):
    """
    An AI provider for interacting with the OpenAI API.

    This class implements the `BaseProvider` interface to send requests to the
    OpenAI API, particularly for use with vision-capable models like GPT-4V.
    It supports both text-only and multimodal (text and image) messages.

    Attributes:
        client: An instance of the `openai.AsyncOpenAI` client.
        model: The specific OpenAI model to be used for API calls.
    """

    def __init__(self, config: DocPixieConfig):
        """
        Initializes the OpenAIProvider.

        Args:
            config: The DocPixie configuration object.

        Raises:
            ValueError: If the OpenAI API key is not provided in the config.
            ImportError: If the `openai` library is not installed.
        """
        super().__init__(config)

        if not config.openai_api_key:
            raise ValueError("OpenAI API key is required")

        try:
            from openai import AsyncOpenAI
            self.client = AsyncOpenAI(api_key=config.openai_api_key)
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
        Processes text-only messages through the OpenAI API.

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
                temperature=temperature
            )

            result = response.choices[0].message.content.strip()
            logger.debug(f"OpenAI text response: {result[:50]}...")

            return result

        except Exception as e:
            logger.error(f"OpenAI text processing failed: {e}")
            raise ProviderError(f"Text processing failed: {e}", "openai")

    async def process_multimodal_messages(
        self,
        messages: List[Dict[str, Any]],
        max_tokens: int = 300,
        temperature: float = 0.3
    ) -> str:
        """
        Processes multimodal messages (text and images) through the OpenAI API.

        This method converts image paths to data URLs and formats the messages
        for the OpenAI multimodal API.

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
                temperature=temperature
            )

            result = response.choices[0].message.content.strip()
            logger.debug(f"OpenAI multimodal response: {result[:50]}...")

            return result

        except Exception as e:
            logger.error(f"OpenAI multimodal processing failed: {e}")
            raise ProviderError(f"Multimodal processing failed: {e}", "openai")

    def _prepare_openai_messages(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Prepares messages for the OpenAI API.

        This method converts any `image_path` content items into the data URL
        format required by the OpenAI API for multimodal inputs.

        Args:
            messages: The list of message dictionaries.

        Returns:
            A new list of messages formatted for the OpenAI API.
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