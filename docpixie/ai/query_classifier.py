"""
Query Classifier for determining if a query requires document retrieval.

This module provides the `QueryClassifier` class, which analyzes a user's
query to decide whether it can be answered directly or if it requires
access to the document store.
"""

import json
import logging

from ..providers.base import BaseProvider
from ..exceptions import QueryClassificationError
from ..core.utils import sanitize_llm_json
from .prompts import QUERY_CLASSIFICATION_PROMPT, SYSTEM_QUERY_CLASSIFIER

logger = logging.getLogger(__name__)


class QueryClassifier:
    """
    Classifies user queries to determine the appropriate processing strategy.

    The primary function of this class is to determine if a query necessitates
    document retrieval and analysis. This allows the RAG agent to bypass the
    retrieval and generation steps for simple, conversational queries.

    Attributes:
        provider: The AI provider for making API calls.
    """

    def __init__(self, provider: BaseProvider):
        """
        Initializes the QueryClassifier.

        Args:
            provider: An instance of a `BaseProvider` subclass.
        """
        self.provider = provider

    async def classify_query(self, query: str) -> dict:
        """
        Classifies a query to determine if it requires document retrieval.

        Args:
            query: The user's query, which may have been reformulated.

        Returns:
            A dictionary containing the classification results, with the keys
            "reasoning" (a string explaining the decision) and "needs_documents"
            (a boolean).

        Raises:
            QueryClassificationError: If the classification process fails or the
                response from the language model is invalid.
        """
        try:
            prompt = QUERY_CLASSIFICATION_PROMPT.format(query=query)
            messages_for_api = [
                {"role": "system", "content": SYSTEM_QUERY_CLASSIFIER},
                {"role": "user", "content": prompt}
            ]
            response = await self.provider.process_text_messages(
                messages=messages_for_api, max_tokens=1024, temperature=0.1
            )

            try:
                result = json.loads(sanitize_llm_json(response))
                if "reasoning" not in result or "needs_documents" not in result:
                    raise QueryClassificationError(
                        f"Missing required fields in classification response: {result}"
                    )
                logger.info(
                    f"Query classified: needs_documents={result['needs_documents']}, "
                    f"reasoning='{result['reasoning']}'"
                )
                return result
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse classification JSON: {response}")
                raise QueryClassificationError(f"Invalid JSON response from classification: {e}")

        except Exception as e:
            logger.error(f"Query classification failed: {e}")
            raise QueryClassificationError(f"Failed to classify query: {e}")
