"""
Configuration for the DocPixie application.

This module defines the `DocPixieConfig` dataclass, which centralizes all
the configuration options for the application. It includes settings for
document processing, storage, AI providers, and the RAG agent.
"""

import os
from dataclasses import dataclass, field
from typing import Tuple, Optional, Dict, Any
from pathlib import Path


@dataclass
class DocPixieConfig:
    """
    A dataclass for storing DocPixie configuration, with sensible defaults.

    This class provides a centralized way to manage all configuration settings.
    It can be instantiated with default values, and can also load settings
    from environment variables or a dictionary.

    Attributes:
        pdf_render_scale: The scale factor for rendering PDF pages. Higher
            values result in better quality but larger files.
        pdf_max_image_size: The maximum dimensions for rendered PDF page images.
        jpeg_quality: The quality setting for JPEG images (1-100).
        thumbnail_size: The dimensions for generated page thumbnails.
        vision_detail: The level of detail for vision model analysis.
        storage_type: The type of storage backend to use ('local', 'memory').
        local_storage_path: The file path for the local storage backend.
        provider: The AI provider to use ('openai', 'anthropic', 'openrouter').
        model: The primary language model for all operations.
        vision_model: The vision-capable model for multimodal analysis.
        openai_api_key: The API key for OpenAI.
        anthropic_api_key: The API key for Anthropic.
        openrouter_api_key: The API key for OpenRouter.
        max_agent_iterations: The maximum number of adaptive planning
            iterations for the agent.
        max_pages_per_task: The maximum number of pages to analyze per task.
        max_tasks_per_plan: The maximum number of tasks in the initial plan.
        max_conversation_turns: The number of conversation turns before
            summarization is triggered.
        turns_to_summarize: The number of initial turns to include in a summary.
        turns_to_keep_full: The number of recent turns to keep in full.
        log_level: The logging level for the application.
        log_requests: Whether to log API requests.
    """

    # Document Processing
    pdf_render_scale: float = 2.0
    pdf_max_image_size: Tuple[int, int] = (1200, 1200)
    jpeg_quality: int = 90
    thumbnail_size: Tuple[int, int] = (256, 256)

    # Processing settings
    vision_detail: str = "high"

    # Storage
    storage_type: str = "local"
    local_storage_path: str = "./docpixie_data"

    # AI Provider Settings
    provider: str = "openai"
    model: str = "gpt-4o"
    vision_model: str = "gpt-4o"

    # API keys
    openai_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    openrouter_api_key: Optional[str] = None

    # Agent Settings
    max_agent_iterations: int = 5
    max_pages_per_task: int = 6
    max_tasks_per_plan: int = 4

    # Conversation Processing
    max_conversation_turns: int = 8
    turns_to_summarize: int = 5
    turns_to_keep_full: int = 3

    # Logging
    log_level: str = "INFO"
    log_requests: bool = False

    def __post_init__(self):
        """Initializes and validates the configuration after instantiation."""
        if self.storage_type == "local":
            Path(self.local_storage_path).mkdir(parents=True, exist_ok=True)

        self.openai_api_key = self.openai_api_key or os.getenv("OPENAI_API_KEY")
        self.anthropic_api_key = self.anthropic_api_key or os.getenv("ANTHROPIC_API_KEY")
        self.openrouter_api_key = self.openrouter_api_key or os.getenv("OPENROUTER_API_KEY")

        self._set_provider_defaults()
        self._validate()

    def _validate(self):
        """Performs validation of the configuration settings."""
        if self.provider == "openai" and not self.openai_api_key:
            raise ValueError("OpenAI API key is required for the OpenAI provider.")
        if self.provider == "anthropic" and not self.anthropic_api_key:
            raise ValueError("Anthropic API key is required for the Anthropic provider.")
        if self.provider == "openrouter" and not self.openrouter_api_key:
            raise ValueError("OpenRouter API key is required for the OpenRouter provider.")
        if self.pdf_render_scale <= 0:
            raise ValueError("PDF render scale must be a positive number.")
        if not 1 <= self.jpeg_quality <= 100:
            raise ValueError("JPEG quality must be between 1 and 100.")

    def _set_provider_defaults(self):
        """Sets default models based on the selected provider, if not already set."""
        provider_defaults = {
            "openai": {"model": "gpt-4o", "vision_model": "gpt-4o"},
            "anthropic": {"model": "claude-3-opus-20240229", "vision_model": "claude-3-opus-20240229"},
            "openrouter": {"model": "openai/gpt-4o", "vision_model": "openai/gpt-4o"}
        }
        if self.provider in provider_defaults:
            defaults = provider_defaults[self.provider]
            if self.model == "gpt-4o":
                self.model = defaults["model"]
            if self.vision_model == "gpt-4o":
                self.vision_model = defaults["vision_model"]

    @classmethod
    def from_dict(cls, config_dict: Dict[str, Any]) -> 'DocPixieConfig':
        """Creates a `DocPixieConfig` instance from a dictionary."""
        return cls(**config_dict)

    @classmethod
    def from_env(cls) -> 'DocPixieConfig':
        """Creates a `DocPixieConfig` instance from environment variables."""
        config_dict = {}
        env_mapping = {
            'DOCPIXIE_PROVIDER': 'provider',
            'DOCPIXIE_STORAGE_PATH': 'local_storage_path',
            'DOCPIXIE_JPEG_QUALITY': ('jpeg_quality', int),
            'DOCPIXIE_LOG_LEVEL': 'log_level',
        }
        for env_var, field_info in env_mapping.items():
            if (value := os.getenv(env_var)) is not None:
                if isinstance(field_info, tuple):
                    field, type_cast = field_info
                    config_dict[field] = type_cast(value)
                else:
                    config_dict[field_info] = value
        return cls(**config_dict)

    def get_query_config(self) -> Dict[str, Any]:
        """Returns a dictionary of settings relevant to query processing."""
        return {'vision_detail': self.vision_detail, 'model': self.model}

    def validate_provider_config(self) -> None:
        """Validates that the required configuration for the selected provider is present."""
        self._validate()
