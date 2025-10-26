"""
Core utility functions for the DocPixie application.

This module provides common utility functions that are used across different
parts of the application.
"""
import re


def sanitize_llm_json(response: str) -> str:
    """
    Sanitizes a JSON response from a language model.

    This function cleans up a string that is expected to be a JSON object by
    removing common artifacts from language model outputs, such as markdown
    code blocks (e.g., ```json ... ```) and extra whitespace.

    Args:
        response: The raw response string from the language model.

    Returns:
        A sanitized JSON string that is ready to be parsed.
    """
    cleaned = response.strip()

    # Remove markdown code block wrappers
    code_block_pattern = r'^```(?:json)?\s*\n?(.*?)\n?```$'
    match = re.match(code_block_pattern, cleaned, re.DOTALL | re.IGNORECASE)

    if match:
        cleaned = match.group(1).strip()

    return cleaned