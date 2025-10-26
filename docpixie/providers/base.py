"""
Base provider interface for vision AI operations.

This module defines the abstract base class for AI providers, establishing a
common interface for processing text and multimodal messages. It also includes
helper methods for handling images and a custom exception class for provider-
related errors.
"""

import base64
from abc import ABC, abstractmethod
from typing import List, Optional
from pathlib import Path
from dataclasses import dataclass
import logging

from ..core.config import DocPixieConfig

logger = logging.getLogger(__name__)


@dataclass
class APIResult:
    """
    A container for API responses that includes the generated text and optional
    cost tracking.

    Attributes:
        text: The text content of the API response.
        cost: The optional cost associated with the API call.
    """
    text: str
    cost: Optional[float] = None


class BaseProvider(ABC):
    """
    An abstract base class for AI vision providers.

    This class defines the common interface that all AI providers in DocPixie
    must implement. It provides a foundation for processing both text-only and
    multimodal (text and image) messages, as well as handling cost tracking
    and image encoding.

    Attributes:
        config: The DocPixie configuration object.
        last_api_cost: The cost of the most recent API call.
        total_cost: The accumulated cost of all API calls.
    """

    def __init__(self, config: DocPixieConfig):
        """
        Initializes the BaseProvider.

        Args:
            config: The DocPixie configuration object.
        """
        self.config = config
        self.last_api_cost: Optional[float] = None
        self.total_cost: float = 0.0

    @abstractmethod
    async def process_text_messages(
        self,
        messages: List[dict],
        max_tokens: int = 512,
        temperature: float = 0.3
    ) -> str:
        """
        Processes a list of text-only messages through the provider's API.

        Args:
            messages: A list of message dictionaries, typically with 'role' and
                'content' keys.
            max_tokens: The maximum number of tokens to generate in the response.
            temperature: The sampling temperature for the generation, controlling
                the randomness of the output.

        Returns:
            The text content of the API response.
        """
        pass

    @abstractmethod
    async def process_multimodal_messages(
        self,
        messages: List[dict],
        max_tokens: int = 300,
        temperature: float = 0.3
    ) -> str:
        """
        Processes a list of messages containing both text and images.

        Args:
            messages: A list of message dictionaries, which may include image
                data.
            max_tokens: The maximum number of tokens to generate in the response.
            temperature: The sampling temperature for the generation.

        Returns:
            The text content of the API response.
        """
        pass

    def get_last_cost(self) -> Optional[float]:
        """
        Retrieves the cost of the last API call, if available.

        Returns:
            The cost of the last API call, or `None` if not available.
        """
        return self.last_api_cost

    def get_total_cost(self) -> float:
        """
        Retrieves the total accumulated cost of all API calls.

        Returns:
            The total cost.
        """
        return self.total_cost

    def reset_cost_tracking(self):
        """Resets the cost tracking attributes to zero."""
        self.last_api_cost = None
        self.total_cost = 0.0

    def _encode_image(self, image_path: str) -> str:
        """
        Encodes an image file to a base64 string for API calls.

        Args:
            image_path: The path to the image file.

        Returns:
            The base64-encoded image string.

        Raises:
            Exception: If the image file cannot be read or encoded.
        """
        try:
            with open(image_path, 'rb') as image_file:
                encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
                return encoded_string
        except Exception as e:
            logger.error(f"Failed to encode image {image_path}: {e}")
            raise

    def _create_image_data_url(self, image_path: str) -> str:
        """
        Creates a data URL for an image file.

        Args:
            image_path: The path to the image file.

        Returns:
            A data URL string for the image.
        """
        encoded_image = self._encode_image(image_path)
        return f"data:image/jpeg;base64,{encoded_image}"

    def _validate_image_path(self, image_path: str) -> bool:
        """
        Validates that an image path exists and points to a file.

        Args:
            image_path: The path to the image file.

        Returns:
            `True` if the path is valid, `False` otherwise.
        """
        path = Path(image_path)
        return path.exists() and path.is_file()


class ProviderError(Exception):
    """
    A custom exception raised for errors related to provider operations.

    Attributes:
        provider: The name of the provider that raised the error.
        image_path: The path to the image being processed when the error
            occurred, if applicable.
    """

    def __init__(self, message: str, provider: str, image_path: str = None):
        """
        Initializes the ProviderError.

        Args:
            message: The error message.
            provider: The name of the provider.
            image_path: The optional path to the image being processed.
        """
        self.provider = provider
        self.image_path = image_path
        super().__init__(message)
