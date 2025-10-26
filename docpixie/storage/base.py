"""
Base storage interface for documents.

This module defines the abstract base class for storage backends in DocPixie.
It establishes a common interface for saving, retrieving, and managing
documents and their associated data.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
import logging

from ..models.document import Document, Page

logger = logging.getLogger(__name__)


class BaseStorage(ABC):
    """
    An abstract base class for storage backends.

    This class defines the essential methods that any storage implementation
    in DocPixie must provide. It ensures a consistent API for document
    management, regardless of the underlying storage mechanism (e.g., local
    filesystem, in-memory).
    """

    @abstractmethod
    async def save_document(self, document: Document) -> str:
        """
        Saves a processed document to the storage.

        Args:
            document: The `Document` object to be saved.

        Returns:
            The unique ID of the saved document.
        """
        pass

    @abstractmethod
    async def get_document(self, document_id: str) -> Optional[Document]:
        """
        Retrieves a document by its unique ID.

        Args:
            document_id: The ID of the document to retrieve.

        Returns:
            The `Document` object if found, otherwise `None`.
        """
        pass

    @abstractmethod
    async def list_documents(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Lists all documents in the storage, returning their metadata.

        Args:
            limit: The maximum number of documents to return.

        Returns:
            A list of dictionaries, where each dictionary represents the
            metadata of a document.
        """
        pass

    @abstractmethod
    async def delete_document(self, document_id: str) -> bool:
        """
        Deletes a document and its associated files from the storage.

        Args:
            document_id: The ID of the document to delete.

        Returns:
            `True` if the deletion was successful, `False` otherwise.
        """
        pass

    @abstractmethod
    async def document_exists(self, document_id: str) -> bool:
        """
        Checks if a document with the given ID exists in the storage.

        Args:
            document_id: The ID of the document to check.

        Returns:
            `True` if the document exists, `False` otherwise.
        """
        pass

    @abstractmethod
    async def get_document_summary(self, document_id: str) -> Optional[str]:
        """
        Retrieves the summary of a document without loading the entire object.

        Args:
            document_id: The ID of the document.

        Returns:
            The document summary as a string, or `None` if not found.
        """
        pass

    @abstractmethod
    async def update_document_summary(self, document_id: str, summary: str) -> bool:
        """
        Updates the summary of a specific document.

        Args:
            document_id: The ID of the document to update.
            summary: The new summary text.

        Returns:
            `True` if the update was successful, `False` otherwise.
        """
        pass

    @abstractmethod
    async def get_all_documents(self) -> List[Document]:
        """
        Retrieves all documents from the storage.

        This method is primarily intended for use by the RAG agent for
        processing.

        Returns:
            A list of all `Document` objects in the storage.
        """
        pass

    @abstractmethod
    async def get_all_pages(self) -> List[Page]:
        """
        Retrieves all pages from all documents in the storage.

        This method is primarily intended for use by the RAG agent.

        Returns:
            A list of all `Page` objects across all documents.
        """
        pass

    async def get_documents_by_ids(self, document_ids: List[str]) -> List[Document]:
        """
        Retrieves multiple documents based on a list of IDs.

        Args:
            document_ids: A list of document IDs to retrieve.

        Returns:
            A list of `Document` objects. This list may be smaller than the
            input list if some documents are not found.
        """
        documents = [doc for doc_id in document_ids if (doc := await self.get_document(doc_id))]
        return documents

    async def search_documents(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Performs a simple text search on document names and summaries.

        This is a default implementation that can be overridden by subclasses
        for more sophisticated search capabilities.

        Args:
            query: The search query string.
            limit: The maximum number of results to return.

        Returns:
            A list of matching document metadata dictionaries.
        """
        all_docs = await self.list_documents()
        matching_docs = []
        query_lower = query.lower()

        for doc_meta in all_docs:
            if any(query_lower in str(doc_meta.get(field, '')).lower() for field in ['name', 'summary']):
                matching_docs.append(doc_meta)
            
            if len(matching_docs) >= limit:
                break

        return matching_docs

    def get_storage_stats(self) -> Dict[str, Any]:
        """
        Retrieves statistics about the storage backend.

        This is a default implementation that can be overridden by subclasses.

        Returns:
            A dictionary containing storage statistics.
        """
        return {
            'backend': self.__class__.__name__,
            'features': ['basic_storage']
        }


class StorageError(Exception):
    """
    A custom exception raised for errors related to storage operations.

    Attributes:
        document_id: The ID of the document associated with the error, if
            applicable.
    """

    def __init__(self, message: str, document_id: Optional[str] = None):
        """
        Initializes the StorageError.

        Args:
            message: The error message.
            document_id: The optional ID of the document being processed.
        """
        self.document_id = document_id
        super().__init__(message)