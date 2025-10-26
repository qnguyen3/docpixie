"""
The main DocPixie API class.

This module provides the primary interface for interacting with the DocPixie
system. It offers a simplified, multimodal RAG (Retrieval-Augmented Generation)
solution that does not require embeddings or vector databases.
"""

import asyncio
from typing import Optional, List, Dict, Any, Union, Callable
from pathlib import Path
import logging

from .models.document import (
    Document, Page, QueryResult, QueryMode,
    DocumentProcessRequest, QueryRequest, DocumentStatus
)
from .models.agent import ConversationMessage
from .core.config import DocPixieConfig
from .processors.factory import ProcessorFactory
from .storage.local import LocalStorage
from .storage.memory import InMemoryStorage
from .storage.base import BaseStorage
from .ai.summarizer import PageSummarizer
from .ai.agent import PixieRAGAgent
from .providers import create_provider
from .utils.async_helpers import sync_wrapper

logger = logging.getLogger(__name__)


class DocPixie:
    """
    The main DocPixie API class for multimodal RAG.

    This class provides a high-level interface for adding, managing, and
    querying documents. It integrates all the components of the DocPixie
    system, including document processing, storage, and the AI-powered RAG
    agent.

    The class offers both asynchronous methods for use in async applications
    and synchronous wrappers for easier adoption in traditional synchronous
    code.
    """

    def __init__(
        self,
        config: Optional[DocPixieConfig] = None,
        storage: Optional[BaseStorage] = None,
        api_key: Optional[str] = None
    ):
        """
        Initializes the DocPixie instance.

        Args:
            config: A `DocPixieConfig` object. If `None`, a default
                configuration is used.
            storage: A storage backend that inherits from `BaseStorage`. If
                `None`, a backend is created based on the configuration.
            api_key: The API key for the AI provider. This can also be set via
                environment variables.
        """
        if config is None:
            config = DocPixieConfig()

        if api_key:
            if config.provider == "openai":
                config.openai_api_key = api_key
            elif config.provider == "anthropic":
                config.anthropic_api_key = api_key

        self.config = config
        self.processor_factory = ProcessorFactory(config)

        if storage is None:
            self.storage = InMemoryStorage(config) if config.storage_type == "memory" else LocalStorage(config)
        else:
            self.storage = storage

        self.provider = create_provider(config)
        self.summarizer = PageSummarizer(config)
        self.agent = PixieRAGAgent(self.provider, self.storage, config)

        logger.info(f"Initialized DocPixie with {config.provider} provider and {type(self.storage).__name__} storage")

    async def add_document(
        self,
        file_path: Union[str, Path],
        document_id: Optional[str] = None,
        document_name: Optional[str] = None
    ) -> Document:
        """
        Adds a document to the DocPixie system.

        This method processes the document file, generates a summary, and saves
        it to the configured storage backend.

        Args:
            file_path: The path to the document file (e.g., PDF, image).
            document_id: An optional custom ID for the document.
            document_name: An optional custom name for the document.

        Returns:
            The processed `Document` object, including its summary.
        """
        file_path = str(file_path)
        logger.info(f"Adding document: {file_path}")

        processor = self.processor_factory.get_processor(file_path)
        document = await processor.process(file_path, document_id)

        if document_name:
            document.name = document_name

        logger.info(f"Generating document summary for {document.name}")
        document = await self.summarizer.summarize_document(document)

        document.status = DocumentStatus.COMPLETED
        await self.storage.save_document(document)

        logger.info(f"Successfully added document {document.id}: {document.name}")
        return document

    async def get_document(self, document_id: str) -> Optional[Document]:
        """
        Retrieves a document by its ID.

        Args:
            document_id: The ID of the document to retrieve.

        Returns:
            The `Document` object if found, otherwise `None`.
        """
        return await self.storage.get_document(document_id)

    async def list_documents(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Lists all documents with their metadata.

        Args:
            limit: The maximum number of documents to return.

        Returns:
            A list of dictionaries, where each dictionary contains the
            metadata of a document.
        """
        return await self.storage.list_documents(limit)

    async def delete_document(self, document_id: str) -> bool:
        """
        Deletes a document and its associated files.

        Args:
            document_id: The ID of the document to delete.

        Returns:
            `True` if the document was successfully deleted, `False` otherwise.
        """
        return await self.storage.delete_document(document_id)

    async def search_documents(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Searches for documents by their name and summary.

        Args:
            query: The search query.
            limit: The maximum number of results to return.

        Returns:
            A list of dictionaries containing the metadata of matching
            documents.
        """
        return await self.storage.search_documents(query, limit)

    async def query(
        self,
        question: str,
        mode: QueryMode = QueryMode.AUTO,
        document_ids: Optional[List[str]] = None,
        max_pages: Optional[int] = None,
        stream: bool = False,
        conversation_history: Optional[List[ConversationMessage]] = None,
        task_update_callback: Optional[Callable] = None
    ) -> QueryResult:
        """
        Queries the documents with a question using the adaptive RAG agent.

        Args:
            question: The user's question.
            mode: The query mode (currently only `AUTO` is supported).
            document_ids: A list of specific document IDs to search. If `None`,
                all documents are searched.
            max_pages: The maximum number of pages to analyze.
            stream: Whether to stream the response (not yet implemented).
            conversation_history: The history of the current conversation.
            task_update_callback: An optional callback function to receive
                updates on the agent's progress.

        Returns:
            A `QueryResult` object containing the answer and metadata.
        """
        logger.info(f"Processing query with adaptive RAG agent: {question}")
        try:
            agent_result = await self.agent.process_query(question, conversation_history, task_update_callback)
            return QueryResult(
                query=agent_result.query,
                answer=agent_result.answer,
                selected_pages=agent_result.get_unique_pages(),
                mode=mode,
                confidence=self._calculate_confidence(agent_result),
                processing_time=agent_result.processing_time_seconds,
                total_cost=agent_result.total_cost,
                metadata={
                    'agent_iterations': agent_result.total_iterations,
                    'tasks_completed': len(agent_result.task_results),
                    'total_pages_analyzed': agent_result.get_total_pages_analyzed(),
                    'agent_mode': 'adaptive',
                }
            )
        except Exception as e:
            logger.error(f"Query processing failed: {e}")
            return QueryResult(
                query=question,
                answer=f"I encountered an error while processing your query: {str(e)}",
                selected_pages=[],
                mode=mode,
                confidence=0.0,
                processing_time=0.0,
                total_cost=0.0,
                metadata={'error': str(e)}
            )

    def _calculate_confidence(self, agent_result: Any) -> float:
        """Calculates a confidence score based on the agent's execution."""
        if not agent_result.task_results:
            return 0.0
        successful_tasks = [r for r in agent_result.task_results if r.analysis and not r.analysis.startswith("Task execution failed")]
        task_success_rate = len(successful_tasks) / len(agent_result.task_results)
        page_boost = min(0.2, agent_result.get_total_pages_analyzed() * 0.02)
        return min(1.0, 0.6 + (task_success_rate * 0.3) + page_boost)

    async def query_with_conversation(
        self,
        question: str,
        conversation_history: List[ConversationMessage],
        mode: QueryMode = QueryMode.AUTO
    ) -> QueryResult:
        """
        A convenience method for performing conversation-aware queries.

        Args:
            question: The current user question.
            conversation_history: The history of previous messages in the
                conversation.
            mode: The query mode.

        Returns:
            A `QueryResult` object that takes the conversation context into
            account.
        """
        return await self.query(
            question=question,
            mode=mode,
            conversation_history=conversation_history
        )

    def supports_file(self, file_path: str) -> bool:
        """
        Checks if a given file type is supported.

        Args:
            file_path: The path to the file.

        Returns:
            `True` if the file type is supported, `False` otherwise.
        """
        return self.processor_factory.supports_file(file_path)

    def get_supported_extensions(self) -> Dict[str, str]:
        """
        Gets a dictionary of all supported file extensions.

        Returns:
            A dictionary mapping file extensions to processor types.
        """
        return self.processor_factory.get_supported_extensions()

    def get_stats(self) -> Dict[str, Any]:
        """
        Retrieves statistics about the DocPixie system.

        Returns:
            A dictionary containing system statistics.
        """
        return {
            'docpixie_version': '0.1.0',
            'config': {
                'provider': self.config.provider,
                'storage_type': self.config.storage_type,
                'max_agent_iterations': self.config.max_agent_iterations,
                'max_pages_per_task': self.config.max_pages_per_task
            },
            'storage': self.storage.get_storage_stats(),
            'summarizer': self.summarizer.get_summary_stats(),
            'agent': self.agent.get_agent_stats(),
            'supported_extensions': list(self.get_supported_extensions().keys()),
            'features': ['adaptive_rag', 'vision_page_selection', 'task_planning', 'conversation_aware']
        }

    # Synchronous API Wrappers
    def add_document_sync(self, file_path: Union[str, Path], document_id: Optional[str] = None, document_name: Optional[str] = None) -> Document:
        """Synchronous version of `add_document`."""
        return sync_wrapper(self.add_document(file_path, document_id, document_name))

    def get_document_sync(self, document_id: str) -> Optional[Document]:
        """Synchronous version of `get_document`."""
        return sync_wrapper(self.get_document(document_id))

    def list_documents_sync(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Synchronous version of `list_documents`."""
        return sync_wrapper(self.list_documents(limit))

    def delete_document_sync(self, document_id: str) -> bool:
        """Synchronous version of `delete_document`."""
        return sync_wrapper(self.delete_document(document_id))

    def query_sync(self, question: str, mode: QueryMode = QueryMode.AUTO, document_ids: Optional[List[str]] = None, max_pages: Optional[int] = None, conversation_history: Optional[List[ConversationMessage]] = None, task_update_callback: Optional[Callable] = None) -> QueryResult:
        """Synchronous version of `query`."""
        return sync_wrapper(self.query(question, mode, document_ids, max_pages, stream=False, conversation_history=conversation_history, task_update_callback=task_update_callback))

    def search_documents_sync(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Synchronous version of `search_documents`."""
        return sync_wrapper(self.search_documents(query, limit))

    def query_with_conversation_sync(self, question: str, conversation_history: List[ConversationMessage], mode: QueryMode = QueryMode.AUTO) -> QueryResult:
        """Synchronous version of `query_with_conversation`."""
        return sync_wrapper(self.query_with_conversation(question, conversation_history, mode))

    # Context Manager Support
    async def __aenter__(self):
        """Asynchronous context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Asynchronous context manager exit."""
        pass

    def __enter__(self):
        """Synchronous context manager entry."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Synchronous context manager exit."""
        pass


def create_docpixie(
    provider: str = "openai",
    api_key: Optional[str] = None,
    storage_path: Optional[str] = None
) -> DocPixie:
    """
    A factory function to create a `DocPixie` instance with a simple configuration.

    Args:
        provider: The AI provider to use ('openai', 'anthropic', 'openrouter').
        api_key: The API key for the provider.
        storage_path: The path for the local storage backend.

    Returns:
        A configured `DocPixie` instance.
    """
    config = DocPixieConfig(
        provider=provider,
        local_storage_path=storage_path or "./docpixie_data"
    )
    return DocPixie(config=config, api_key=api_key)


def create_memory_docpixie(
    provider: str = "openai",
    api_key: Optional[str] = None
) -> DocPixie:
    """
    A factory function to create a `DocPixie` instance with in-memory storage.

    This is useful for testing and scenarios where data persistence is not
    required.

    Args:
        provider: The AI provider to use.
        api_key: The API key for the provider.

    Returns:
        A `DocPixie` instance configured with in-memory storage.
    """
    config = DocPixieConfig(
        provider=provider,
        storage_type="memory"
    )
    return DocPixie(config=config, api_key=api_key)