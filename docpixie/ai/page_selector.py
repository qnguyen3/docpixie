"""
Vision-based page selector for the DocPixie RAG Agent.

This module provides the `VisionPageSelector`, which is a core component of
the DocPixie system. It uses a vision-capable language model to analyze the
images of document pages directly, selecting the most relevant ones for a
given task.
"""

import json
import logging
from typing import List, Dict, Any, Optional

from ..models.document import Page
from ..providers.base import BaseProvider
from ..core.config import DocPixieConfig
from ..exceptions import PageSelectionError
from ..core.utils import sanitize_llm_json
from .prompts import SYSTEM_PAGE_SELECTOR, USER_VISION_ANALYSIS, VISION_PAGE_SELECTION_PROMPT

logger = logging.getLogger(__name__)


class VisionPageSelector:
    """
    Selects relevant document pages by analyzing their images with a vision model.

    This class implements a vision-first approach to page selection, which is a
    key feature of the DocPixie agent. Instead of relying on text summaries, it
    sends the actual page images to a multimodal model to determine their
    relevance to a given task.

    Attributes:
        provider: The AI provider for making API calls.
        config: The DocPixie configuration object.
    """

    def __init__(self, provider: BaseProvider, config: DocPixieConfig):
        """
        Initializes the VisionPageSelector.

        Args:
            provider: An instance of a `BaseProvider` subclass.
            config: The DocPixie configuration object.
        """
        self.provider = provider
        self.config = config

    async def select_pages_for_task(
        self,
        query: str,
        query_description: str,
        task_pages: List[Page]
    ) -> List[Page]:
        """
        Selects the most relevant pages for a task by analyzing their images.

        Args:
            query: The question or task to find relevant pages for.
            query_description: A more detailed description of the task.
            task_pages: The list of pages to select from.

        Returns:
            A list of the selected `Page` objects, ordered by relevance.

        Raises:
            PageSelectionError: If the page selection process fails.
        """
        if not task_pages:
            logger.warning("No pages provided for selection")
            return []
        try:
            logger.info(f"Selecting most relevant pages from {len(task_pages)} task pages")
            messages = self._build_vision_selection_messages(query, query_description, task_pages)
            result = await self.provider.process_multimodal_messages(
                messages=messages, max_tokens=200, temperature=0.1
            )
            selected_pages = self._parse_page_selection(result, task_pages)
            logger.info(f"Successfully selected {len(selected_pages)} pages")
            return selected_pages
        except Exception as e:
            logger.error(f"Vision page selection failed: {e}")
            raise PageSelectionError(f"Failed to select pages for task: {e}")

    def _build_vision_selection_messages(
        self,
        query: str,
        query_description: str,
        all_pages: List[Page]
    ) -> List[Dict[str, Any]]:
        """
        Builds the multimodal message payload for the vision model.

        This method constructs a list of messages that includes the system
        prompt, all the page images, and the user's query, formatted for a
        multimodal API call.
        """
        user_content = []
        for i, page in enumerate(all_pages, 1):
            user_content.extend([
                {"type": "image_path", "image_path": page.image_path, "detail": self.config.vision_detail},
                {"type": "text", "text": f"[Page {i}]"}
            ])
        user_content.append({
            "type": "text",
            "text": VISION_PAGE_SELECTION_PROMPT.format(query=query, query_description=query_description)
        })
        return [
            {"role": "system", "content": SYSTEM_PAGE_SELECTOR},
            {"role": "user", "content": user_content}
        ]

    def _parse_page_selection(self, result: str, all_pages: List[Page]) -> List[Page]:
        """
        Parses the page selection response from the vision model.

        Args:
            result: The JSON string response from the model.
            all_pages: The original list of pages that were analyzed.

        Returns:
            A list of the selected `Page` objects.

        Raises:
            PageSelectionError: If the response is not valid JSON or if no
                valid pages are selected.
        """
        try:
            selection_data = json.loads(sanitize_llm_json(result))
            selected_indices = selection_data.get("selected_pages", [])
            selected_pages = [
                all_pages[idx - 1]
                for idx in selected_indices
                if isinstance(idx, int) and 1 <= idx <= len(all_pages)
            ]
            if not selected_pages:
                logger.error("No valid pages selected by vision model")
                raise PageSelectionError("Vision model failed to select any valid pages")
            return selected_pages
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            logger.error(f"Failed to parse page selection JSON: {e}")
            logger.debug(f"Raw vision model response: {result}")
            raise PageSelectionError(f"Failed to parse vision model page selection response: {e}, raw response: \n{result}")
