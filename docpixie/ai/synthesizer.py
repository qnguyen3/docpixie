"""
Response synthesizer for the DocPixie RAG Agent.

This module provides the `ResponseSynthesizer` class, which is responsible
for combining the results of multiple agent tasks into a single, coherent,
and comprehensive final answer.
"""

import logging
from typing import List

from ..models.agent import TaskResult
from ..providers.base import BaseProvider
from .prompts import SYNTHESIS_PROMPT, SYSTEM_SYNTHESIS

logger = logging.getLogger(__name__)


class ResponseSynthesizer:
    """
    Synthesizes multiple task results into a comprehensive final response.

    This class takes the findings from various agent tasks, each of which may
    have focused on a different aspect of the user's query, and weaves them
    together into a single, well-structured answer.

    Attributes:
        provider: The AI provider for making API calls.
    """

    def __init__(self, provider: BaseProvider):
        """
        Initializes the ResponseSynthesizer.

        Args:
            provider: An instance of a `BaseProvider` subclass.
        """
        self.provider = provider

    async def synthesize_response(
        self,
        original_query: str,
        task_results: List[TaskResult]
    ) -> str:
        """
        Synthesizes a final response from a list of task results.

        Args:
            original_query: The user's original, unmodified query.
            task_results: A list of `TaskResult` objects from the agent's
                executed plan.

        Returns:
            A string containing the synthesized final answer.
        """
        if not task_results:
            logger.warning("No task results provided for synthesis")
            return "I couldn't find any relevant information to answer your query."

        try:
            logger.info(f"Synthesizing response from {len(task_results)} task results")
            results_text = self._build_results_text(task_results)
            prompt = SYNTHESIS_PROMPT.format(original_query=original_query, results_text=results_text)
            messages = [
                {"role": "system", "content": SYSTEM_SYNTHESIS},
                {"role": "user", "content": prompt}
            ]
            result = await self.provider.process_text_messages(
                messages=messages, max_tokens=2048, temperature=0.2
            )
            logger.info("Successfully synthesized final response")
            return result.strip()
        except Exception as e:
            logger.error(f"Failed to synthesize response: {e}")
            return self._create_fallback_response(original_query, task_results)

    def _build_results_text(self, task_results: List[TaskResult]) -> str:
        """Formats the results of all tasks into a single string."""
        return "\n".join([
            f"TASK {i}: {result.task.name}\nDescription: {result.task.description}\nAnalysis: {result.analysis}\n\n---"
            for i, result in enumerate(task_results, 1)
        ])

    def _create_fallback_response(self, original_query: str, task_results: List[TaskResult]) -> str:
        """Creates a simple, direct response if the synthesis process fails."""
        logger.warning("Using fallback response synthesis")
        response_parts = [
            f"Based on my analysis of the documents, here's what I found regarding your query: {original_query}\n"
        ]
        for result in task_results:
            response_parts.extend([f"**{result.task.name}:**", result.analysis, ""])
        return "\n".join(response_parts)

    async def synthesize_single_result(self, original_query: str, task_result: TaskResult) -> str:
        """
        Handles the synthesis for a single task result.

        Args:
            original_query: The user's original query.
            task_result: The single `TaskResult` to present.

        Returns:
            A formatted response for the single task.
        """
        try:
            return await self.synthesize_response(original_query, [task_result])
        except Exception as e:
            logger.error(f"Failed to synthesize single result: {e}")
            return (
                "Based on my analysis, here's what I found regarding your query:\n\n"
                f"**{task_result.task.name}**\n{task_result.analysis}"
            )

    def validate_synthesis_quality(self, synthesized_response: str) -> bool:
        """
        Performs a basic validation of the synthesis quality.

        Args:
            synthesized_response: The synthesized response to validate.

        Returns:
            `True` if the response meets basic quality criteria, `False` otherwise.
        """
        if not synthesized_response or not synthesized_response.strip() or len(synthesized_response.strip()) < 50:
            return False
        if "SYNTHESIS_PROMPT" in synthesized_response:
            return False
        if "I couldn't find" in synthesized_response and len(synthesized_response) < 100:
            return False
        return True
