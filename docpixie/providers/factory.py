"""
Provider factory for creating AI vision providers.

This module provides a factory function to instantiate the appropriate AI
provider based on the application's configuration. It helps to decouple the
provider creation logic from the rest of the application.
"""

from typing import Union

from .base import BaseProvider
from .openai import OpenAIProvider
from .anthropic import AnthropicProvider
from .openrouter import OpenRouterProvider
from ..core.config import DocPixieConfig


def create_provider(config: DocPixieConfig) -> BaseProvider:
    """
    Creates and returns an AI provider instance based on the configuration.

    This factory function selects the appropriate provider class (e.g.,
    OpenAIProvider, AnthropicProvider) based on the `provider` attribute of the
    `DocPixieConfig` object and initializes it with the given configuration.

    Args:
        config: The DocPixie configuration object.

    Returns:
        An instance of a class that inherits from `BaseProvider`.

    Raises:
        ValueError: If the specified provider is not supported.
    """
    provider_map = {
        "openai": OpenAIProvider,
        "anthropic": AnthropicProvider,
        "openrouter": OpenRouterProvider,
    }
    provider_class = provider_map.get(config.provider)
    if provider_class:
        return provider_class(config)
    else:
        raise ValueError(f"Unsupported provider: {config.provider}")


def get_available_providers() -> list[str]:
    """
    Returns a list of available provider names.

    Returns:
        A list of strings, where each string is a supported provider name.
    """
    return ["openai", "anthropic", "openrouter"]


def validate_provider_config(provider: str, config: DocPixieConfig) -> bool:
    """
    Validates the configuration for a specific provider.

    This function checks if the necessary configuration options (e.g., API keys,
    models) are present in the `DocPixieConfig` object for the given provider.

    Args:
        provider: The name of the provider to validate.
        config: The DocPixie configuration object.

    Returns:
        `True` if the configuration is valid for the provider.

    Raises:
        ValueError: If the provider is unknown or the configuration is invalid.
    """
    if provider not in get_available_providers():
        raise ValueError(f"Unknown provider: {provider}")

    required_keys = {
        "openai": ["openai_api_key", "vision_model"],
        "anthropic": ["anthropic_api_key", "vision_model"],
        "openrouter": ["openrouter_api_key", "vision_model"],
    }

    for key in required_keys.get(provider, []):
        if not getattr(config, key, None):
            raise ValueError(f"{key.replace('_', ' ').title()} is required for {provider}")

    return True