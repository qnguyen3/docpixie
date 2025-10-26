"""
In-memory storage backend for testing and development.

This module provides a non-persistent, in-memory implementation of the
`BaseStorage` interface. It is primarily used for testing, development, and
scenarios where data persistence is not required.
"""

import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime
import logging
import copy

from .base import BaseStorage, StorageError
from ..models.document import Document, Page
from ..core.config import DocPixieConfig

logger = logging.getLogger(__name__)


class InMemoryStorage(BaseStorage):
    """
    An in-memory storage backend for documents.

    This class provides a simple, non-persistent storage solution that keeps
    all documents and their data in memory. It is ideal for testing and
    development purposes.

    Attributes:
        config: The DocPixie configuration object.
    """

    def __init__(self, config: DocPixieConfig):
        """
        Initializes the InMemoryStorage.

        Args:
            config: The DocPixie configuration object.
        """
        self.config = config
        self._documents: Dict[str, Document] = {}
        self._document_summaries: Dict[str, str] = {}
        self._created_at = datetime.now()
        logger.info("Initialized in-memory storage")

    async def save_document(self, document: Document) -> str:
        """Saves a document to the in-memory store."""
        try:
            stored_document = copy.deepcopy(document)
            self._documents[document.id] = stored_document
            if document.summary:
                self._document_summaries[document.id] = document.summary
            logger.info(f"Saved document {document.id} to memory ({len(document.pages)} pages)")
            return document.id
        except Exception as e:
            logger.error(f"Failed to save document {document.id} to memory: {e}")
            raise StorageError(f"Failed to save document: {e}", document.id)

    async def get_document(self, document_id: str) -> Optional[Document]:
        """Retrieves a document from the in-memory store."""
        try:
            document = self._documents.get(document_id)
            return copy.deepcopy(document) if document else None
        except Exception as e:
            logger.error(f"Failed to get document {document_id} from memory: {e}")
            raise StorageError(f"Failed to get document: {e}", document_id)

    async def list_documents(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Lists all documents in the in-memory store."""
        try:
            documents = [
                self._create_doc_info(doc_id, doc)
                for doc_id, doc in self._documents.items()
            ]
            documents.sort(key=lambda x: x['created_at'], reverse=True)
            return documents[:limit] if limit else documents
        except Exception as e:
            logger.error(f"Failed to list documents in memory: {e}")
            raise StorageError(f"Failed to list documents: {e}")

    async def delete_document(self, document_id: str) -> bool:
        """Deletes a document from the in-memory store."""
        try:
            if document_id in self._documents:
                del self._documents[document_id]
                self._document_summaries.pop(document_id, None)
                logger.info(f"Deleted document {document_id} from memory")
                return True
            logger.warning(f"Document {document_id} not found in memory")
            return False
        except Exception as e:
            logger.error(f"Failed to delete document {document_id} from memory: {e}")
            raise StorageError(f"Failed to delete document: {e}", document_id)

    async def document_exists(self, document_id: str) -> bool:
        """Checks if a document exists in the in-memory store."""
        return document_id in self._documents

    async def get_document_summary(self, document_id: str) -> Optional[str]:
        """Retrieves a document's summary from the in-memory store."""
        return self._document_summaries.get(document_id)

    async def update_document_summary(self, document_id: str, summary: str) -> bool:
        """Updates a document's summary in the in-memory store."""
        try:
            if document_id in self._documents:
                self._documents[document_id].summary = summary
                self._document_summaries[document_id] = summary
                logger.info(f"Updated summary for document {document_id} in memory")
                return True
            logger.warning(f"Document {document_id} not found for summary update")
            return False
        except Exception as e:
            logger.error(f"Failed to update summary for {document_id} in memory: {e}")
            return False

    async def search_documents(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Performs a simple text search on documents in memory."""
        try:
            matching_docs = []
            query_lower = query.lower()
            for doc_id, document in self._documents.items():
                summary = self._document_summaries.get(doc_id, '')
                if query_lower in document.name.lower() or query_lower in summary.lower():
                    doc_info = self._create_doc_info(doc_id, document)
                    doc_info['relevance_score'] = self._calculate_relevance(query_lower, document, summary)
                    matching_docs.append(doc_info)

            matching_docs.sort(key=lambda x: x['relevance_score'], reverse=True)
            return matching_docs[:limit]
        except Exception as e:
            logger.error(f"Failed to search documents in memory: {e}")
            return []

    async def get_all_documents(self) -> List[Document]:
        """Retrieves all documents from the in-memory store."""
        return list(copy.deepcopy(list(self._documents.values())))

    async def get_all_pages(self) -> List[Page]:
        """Retrieves all pages from all documents in the in-memory store."""
        return [
            page
            for document in self._documents.values()
            for page in (document.pages or [])
        ]

    def get_storage_stats(self) -> Dict[str, Any]:
        """Retrieves statistics about the in-memory storage."""
        try:
            return {
                'backend': 'InMemoryStorage',
                'total_documents': self.get_document_count(),
                'total_pages': self.get_total_pages(),
                'created_at': self._created_at.isoformat(),
                'features': ['in_memory', 'fast_access', 'search', 'testing']
            }
        except Exception as e:
            return {'backend': 'InMemoryStorage', 'error': str(e)}

    def clear_all(self):
        """Clears all documents from the in-memory store."""
        self._documents.clear()
        self._document_summaries.clear()
        logger.info("Cleared all documents from memory")

    def get_document_count(self) -> int:
        """Returns the total number of documents in memory."""
        return len(self._documents)

    def get_total_pages(self) -> int:
        """Returns the total number of pages across all documents."""
        return sum(len(doc.pages) for doc in self._documents.values())

    # Helper methods
    def _create_doc_info(self, doc_id: str, document: Document) -> Dict[str, Any]:
        return {
            'id': document.id,
            'name': document.name,
            'summary': self._document_summaries.get(doc_id),
            'page_count': len(document.pages),
            'created_at': document.created_at.isoformat(),
            'updated_at': document.created_at.isoformat(),  # No update tracking in memory
            'status': document.status.value
        }

    def _calculate_relevance(self, query: str, document: Document, summary: str) -> float:
        score = 0.0
        if query in document.name.lower():
            score += 10.0
        score += summary.lower().count(query) * 2.0
        return score