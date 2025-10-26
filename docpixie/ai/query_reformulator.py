"""
Query Reformulator for creating optimized search queries.

This module provides the `QueryReformulator` class, which takes a user's
query and the conversation context to create a new, standalone query that is
optimized for document retrieval.
"""

import json
import logging

from ..providers.base import BaseProvider
from ..exceptions import QueryReformulationError
from ..core.utils import sanitize_llm_json
from .prompts import QUERY_REFORMULATION_PROMPT, SYSTEM_QUERY_REFORMULATOR

logger = logging.getLogger(__name__)


class QueryReformulator:
    """
    Reformulates user queries to be more effective for document retrieval.

    This class resolves ambiguities and references in a user's query by
    incorporating the conversation context. For example, it can resolve
    pronouns like "it" or "that" to their specific referents from earlier in
    the conversation.

    The key objectives of the reformulation are:
    - Resolve pronouns and other references.
    - Keep the query concise and focused on the current user intent.
    - Avoid combining multiple questions into one.
    - Maintain a query length that is optimal for search.

    Attributes:
        provider: The AI provider for making API calls.
    """

    def __init__(self, provider: BaseProvider):
        """
        Initializes the QueryReformulator.

        Args:
            provider: An instance of a `BaseProvider` subclass.
        """
        self.provider = provider

    async def reformulate_with_context(
        self,
        current_query: str,
        conversation_context: str
    ) -> str:
        """
        Reformulates a query using the conversation context.

        Args:
            current_query: The user's most recent query.
            conversation_context: A string representing the processed context
                from the `ContextProcessor`.

        Returns:
            The reformulated, standalone query.

        Raises:
            QueryReformulationError: If the reformulation process fails or the
                response from the language model is invalid.
        """
        try:
            prompt = QUERY_REFORMULATION_PROMPT.format(
                conversation_context=conversation_context,
                recent_topics="",  # Let the AI extract topics from the context
                current_query=current_query
            )
            messages_for_api = [
                {"role": "system", "content": SYSTEM_QUERY_REFORMULATOR},
                {"role": "user", "content": prompt}
            ]
            response = await self.provider.process_text_messages(
                messages=messages_for_api, max_tokens=8192, temperature=0.2
            )

            try:
                result = json.loads(sanitize_llm_json(response))
                reformulated = result.get("reformulated_query", current_query)
                logger.info(f"Query reformulation: '{current_query}' → '{reformulated}'")
                return reformulated
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse reformulation JSON: {response}")
                raise QueryReformulationError(f"Invalid JSON response from reformulation: {e}")

        except Exception as e:
            logger.error(f"Query reformulation failed: {e}")
            raise QueryReformulationError(f"Failed to reformulate query: {e}")
