"""
Global configuration management for the DocPixie CLI.

This module handles the loading, saving, and accessing of configuration data
for the CLI, including API keys, model preferences, and other user settings.
"""

import json
import os
from pathlib import Path
from typing import Optional, Dict, Any
from dataclasses import dataclass, asdict, field

# Lists of recommended models for different purposes
PLANNING_MODELS = [
    "anthropic/claude-opus-4.1", "anthropic/claude-sonnet-4", "anthropic/claude-3.5-haiku",
    "google/gemini-2.5-flash", "google/gemini-2.5-pro", "openai/gpt-5", "openai/gpt-5-mini",
    "openai/gpt-4.1", "openai/gpt-4.1-mini", "qwen/qwen-max", "qwen/qwen-plus",
    "nousresearch/hermes-4-70b", "deepseek/deepseek-chat-v3.1", "mistralai/mistral-medium-3.1",
]
VISION_MODELS = [
    "google/gemini-2.5-pro", "google/gemini-2.5-flash", "google/gemini-2.5-flash-lite",
    "openai/gpt-4.1", "openai/gpt-4.1-mini", "openai/gpt-4.1-nano", "anthropic/claude-sonnet-4",
]


@dataclass
class CLIConfig:
    """
    A dataclass for storing the CLI configuration.

    This configuration is typically stored in `~/.docpixie/config.json`.
    """
    openrouter_api_key: Optional[str] = None
    text_model: str = "qwen/qwen-plus"
    vision_model: str = "google/gemini-2.5-flash"
    last_conversation_id: Optional[str] = None
    theme: str = "default"
    auto_index_on_startup: bool = True
    max_conversation_history: int = 20

    def to_dict(self) -> Dict[str, Any]:
        """Converts the configuration to a dictionary for JSON serialization."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'CLIConfig':
        """Creates a `CLIConfig` instance from a dictionary."""
        return cls(**data)


class ConfigManager:
    """
    Manages the global configuration for the DocPixie CLI.

    This class handles all interactions with the configuration file, including
    loading, saving, and providing access to various settings.

    Attributes:
        config_dir: The path to the configuration directory (`~/.docpixie`).
        config_file: The path to the configuration file.
        conversations_dir: The path to the directory where conversations are stored.
        config: The loaded `CLIConfig` object.
    """

    def __init__(self):
        """Initializes the `ConfigManager`."""
        self.config_dir = Path.home() / ".docpixie"
        self.config_file = self.config_dir / "config.json"
        self.conversations_dir = self.config_dir / "conversations"
        self.config_dir.mkdir(exist_ok=True)
        self.conversations_dir.mkdir(exist_ok=True)
        self.config = self.load_config()

    def load_config(self) -> CLIConfig:
        """Loads the configuration from the file, or creates a default one."""
        if self.config_file.exists():
            try:
                with open(self.config_file, 'r') as f:
                    return CLIConfig.from_dict(json.load(f))
            except Exception as e:
                print(f"Warning: Failed to load config: {e}")
        config = CLIConfig()
        if env_key := os.getenv("OPENROUTER_API_KEY"):
            config.openrouter_api_key = env_key
        return config

    def save_config(self):
        """Saves the current configuration to the file."""
        try:
            with open(self.config_file, 'w') as f:
                json.dump(self.config.to_dict(), f, indent=2)
        except Exception as e:
            print(f"Error saving config: {e}")

    def get_api_key(self) -> Optional[str]:
        """
        Retrieves the OpenRouter API key.

        It first checks the config file, then falls back to the environment variable.
        """
        return self.config.openrouter_api_key or os.getenv("OPENROUTER_API_KEY")

    def set_api_key(self, api_key: str):
        """Sets and saves the OpenRouter API key."""
        self.config.openrouter_api_key = api_key
        self.save_config()

    def has_api_key(self) -> bool:
        """Checks if an API key is configured."""
        return bool(self.get_api_key())

    def get_models(self) -> tuple[str, str]:
        """Returns the configured text and vision models."""
        return self.config.text_model, self.config.vision_model

    def set_models(self, text_model: str = None, vision_model: str = None):
        """Updates and saves the model configuration."""
        if text_model:
            self.config.text_model = text_model
        if vision_model:
            self.config.vision_model = vision_model
        self.save_config()

    def get_conversation_path(self, conversation_id: str) -> Path:
        """Returns the file path for a specific conversation."""
        return self.conversations_dir / f"{conversation_id}.json"

    def get_all_conversations(self) -> list[Path]:
        """Returns a list of all saved conversation files."""
        return list(self.conversations_dir.glob("*.json"))

    def validate_api_key(self, api_key: str) -> bool:
        """
        Performs a basic validation of an API key.

        Args:
            api_key: The API key to validate.

        Returns:
            `True` if the key is likely valid, `False` otherwise.
        """
        return bool(api_key and len(api_key) > 10)


_config_manager: Optional[ConfigManager] = None


def get_config_manager() -> ConfigManager:
    """
    Returns the singleton instance of the `ConfigManager`.
    """
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager
