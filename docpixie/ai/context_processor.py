"""
Context Processor for handling conversation history.

This module provides the `ContextProcessor` class, which is responsible for
managing and summarizing conversation history to create an optimized context
for the RAG agent.
"""

import logging
from typing import List, Tuple, Optional

from ..models.agent import ConversationMessage
from ..providers.base import BaseProvider
from ..core.config import DocPixieConfig
from ..exceptions import ContextProcessingError
from .prompts import CONVERSATION_SUMMARIZATION_PROMPT

logger = logging.getLogger(__name__)


class ContextProcessor:
    """
    Processes conversation history to create an optimized context for the RAG agent.

    When a conversation exceeds a certain number of turns, this class summarizes
    the earlier parts of the conversation while keeping the most recent turns
    in full. This helps to maintain context without exceeding the token limits
    of the language models.

    Attributes:
        provider: The AI provider for making API calls.
        max_turns_before_summary: The number of turns after which to start
            summarizing the conversation.
        turns_to_summarize: The number of initial turns to include in the
            summary.
        turns_to_keep_full: The number of recent turns to keep in their
            entirety.
    """

    def __init__(self, provider: BaseProvider, config: DocPixieConfig):
        """
        Initializes the ContextProcessor.

        Args:
            provider: An instance of a `BaseProvider` subclass.
            config: The DocPixie configuration object.
        """
        self.provider = provider
        self.max_turns_before_summary = config.max_conversation_turns
        self.turns_to_summarize = config.turns_to_summarize
        self.turns_to_keep_full = config.turns_to_keep_full

    async def process_conversation_context(
        self,
        messages: List[ConversationMessage],
        current_query: str
    ) -> Tuple[str, List[ConversationMessage]]:
        """
        Processes the conversation history and returns an optimized context.

        If the conversation is short, the full history is returned. If it is
        long, a summary of the early conversation is generated and combined with
        the recent messages.

        Args:
            messages: A list of `ConversationMessage` objects.
            current_query: The current user query.

        Returns:
            A tuple containing:
            - A string with the processed context for the RAG agent.
            - A list of `ConversationMessage` objects for display purposes.

        Raises:
            ContextProcessingError: If the context processing fails.
        """
        try:
            if self._count_turns(messages) <= self.max_turns_before_summary:
                return self._format_messages_as_context(messages), messages

            logger.info(f"Conversation has {self._count_turns(messages)} turns, applying context summarization")

            messages_to_summarize, messages_to_keep = self._split_messages_for_summary(messages)
            summary = await self._summarize_conversation_chunk(messages_to_summarize)

            context_parts = [f"Previous Conversation Summary:\n{summary}\n"]
            if messages_to_keep:
                context_parts.extend(["Recent Conversation:", self._format_messages_as_context(messages_to_keep)])
            context_parts.append(f"\nCurrent Query: {current_query}")
            final_context = "\n".join(context_parts)

            summary_message = ConversationMessage(
                role="system",
                content=f"[Conversation Summary of First {self.turns_to_summarize} Turns]\n{summary}"
            )
            display_messages = [summary_message] + messages_to_keep
            return final_context, display_messages

        except Exception as e:
            logger.error(f"Context processing failed: {e}")
            raise ContextProcessingError(f"Failed to process conversation context: {e}")

    def _count_turns(self, messages: List[ConversationMessage]) -> int:
        """Counts the number of turns in a conversation (one user message per turn)."""
        return sum(1 for msg in messages if msg.role == "user")

    def _split_messages_for_summary(
        self,
        messages: List[ConversationMessage]
    ) -> Tuple[List[ConversationMessage], List[ConversationMessage]]:
        """Splits messages into a part to be summarized and a part to be kept."""
        turn_count = 0
        split_index = 0
        for i in range(0, len(messages), 2):
            if i + 1 < len(messages) and messages[i].role == "user":
                turn_count += 1
                if turn_count == self.turns_to_summarize:
                    split_index = i + 2
                    break

        messages_to_summarize = messages[:split_index]
        messages_to_keep = messages[split_index:]

        if self.turns_to_keep_full > 0:
            max_messages_to_keep = self.turns_to_keep_full * 2
            if len(messages_to_keep) > max_messages_to_keep:
                messages_to_keep = messages_to_keep[-max_messages_to_keep:]

        return messages_to_summarize, messages_to_keep

    def _format_messages_as_context(self, messages: List[ConversationMessage]) -> str:
        """Formats a list of messages into a readable string."""
        return "\n\n".join(f"{'User' if msg.role == 'user' else 'Assistant'}: {msg.content}" for msg in messages)

    async def _summarize_conversation_chunk(self, messages: List[ConversationMessage]) -> str:
        """Summarizes a chunk of conversation using the language model."""
        try:
            conversation_text = self._format_messages_as_context(messages)
            prompt = CONVERSATION_SUMMARIZATION_PROMPT.format(conversation_text=conversation_text)
            messages_for_api = [
                {"role": "system", "content": "You are a helpful assistant that creates concise conversation summaries."},
                {"role": "user", "content": prompt}
            ]
            summary = await self.provider.process_text_messages(
                messages=messages_for_api, max_tokens=500, temperature=0.3
            )
            return summary.strip()
        except Exception as e:
            logger.error(f"Conversation summarization failed: {e}")
            raise ContextProcessingError(f"Failed to summarize conversation: {e}")
