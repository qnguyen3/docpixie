"""
Local file system storage backend.

This module provides a concrete implementation of the `BaseStorage` interface
that uses the local file system to store documents, their pages, and metadata.
It is a simplified version of the `LocalStorage` used in the production
DocPixie application.
"""

import os
import json
import shutil
import asyncio
from typing import List, Dict, Any, Optional
from pathlib import Path
import logging
from datetime import datetime

from .base import BaseStorage, StorageError
from ..models.document import Document, Page
from ..core.config import DocPixieConfig

logger = logging.getLogger(__name__)


class LocalStorage(BaseStorage):
    """
    A storage backend that uses the local file system.

    This class implements the `BaseStorage` interface, providing a way to
    store and manage documents on the local disk. Each document is stored in
    its own directory, containing a `metadata.json` file and a `pages`
    subdirectory for the page images.

    Attributes:
        config: The DocPixie configuration object.
        base_path: The root directory for the local storage.
    """

    def __init__(self, config: DocPixieConfig):
        """
        Initializes the LocalStorage.

        Args:
            config: The DocPixie configuration object.
        """
        self.config = config
        self.base_path = Path(config.local_storage_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
        logger.info(f"Initialized local storage at: {self.base_path}")

    def _doc_dir(self, document_id: str) -> Path:
        """
        Returns the path to the directory for a specific document.

        Args:
            document_id: The ID of the document.

        Returns:
            The path to the document's directory.
        """
        return self.base_path / document_id

    def _metadata_path(self, document_id: str) -> Path:
        """
        Returns the path to the metadata file for a specific document.

        Args:
            document_id: The ID of the document.

        Returns:
            The path to the metadata JSON file.
        """
        return self._doc_dir(document_id) / "metadata.json"

    def _pages_dir(self, document_id: str) -> Path:
        """
        Returns the path to the pages directory for a specific document.

        Args:
            document_id: The ID of the document.

        Returns:
            The path to the directory containing the page images.
        """
        return self._doc_dir(document_id) / "pages"

    async def save_document(self, document: Document) -> str:
        """Saves a document to the local storage."""
        try:
            doc_dir = self._doc_dir(document.id)
            pages_dir = self._pages_dir(document.id)
            doc_dir.mkdir(parents=True, exist_ok=True)
            pages_dir.mkdir(parents=True, exist_ok=True)

            stored_pages = await self._store_page_images(document, pages_dir)

            metadata = self._create_document_metadata(document, stored_pages)
            with open(self._metadata_path(document.id), 'w') as f:
                json.dump(metadata, f, indent=2)

            logger.info(f"Saved document {document.id} with {len(stored_pages)} pages")
            return document.id

        except Exception as e:
            logger.error(f"Failed to save document {document.id}: {e}")
            doc_dir = self._doc_dir(document.id)
            if doc_dir.exists():
                shutil.rmtree(doc_dir, ignore_errors=True)
            raise StorageError(f"Failed to save document: {e}", document.id)

    async def get_document(self, document_id: str) -> Optional[Document]:
        """Retrieves a document from the local storage."""
        try:
            metadata_path = self._metadata_path(document_id)
            if not metadata_path.exists():
                return None

            with open(metadata_path, 'r') as f:
                metadata = json.load(f)

            return self._reconstruct_document(metadata)

        except Exception as e:
            logger.error(f"Failed to load document {document_id}: {e}")
            raise StorageError(f"Failed to load document: {e}", document_id)

    async def list_documents(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Lists all documents in the local storage."""
        try:
            documents = []
            if not self.base_path.exists():
                return documents

            doc_dirs = [d for d in self.base_path.iterdir() if d.is_dir()]
            for doc_dir in doc_dirs:
                try:
                    metadata_path = doc_dir / "metadata.json"
                    if metadata_path.exists():
                        with open(metadata_path, 'r') as f:
                            metadata = json.load(f)
                        documents.append(self._extract_document_info(metadata))
                except Exception as e:
                    logger.warning(f"Failed to read metadata for {doc_dir.name}: {e}")
                
                if limit and len(documents) >= limit:
                    break

            documents.sort(key=lambda x: x['created_at'], reverse=True)
            return documents

        except Exception as e:
            logger.error(f"Failed to list documents: {e}")
            raise StorageError(f"Failed to list documents: {e}")

    async def delete_document(self, document_id: str) -> bool:
        """Deletes a document from the local storage."""
        try:
            doc_dir = self._doc_dir(document_id)
            if doc_dir.exists():
                await asyncio.to_thread(shutil.rmtree, doc_dir)
                logger.info(f"Deleted document {document_id}")
                return True
            logger.warning(f"Document directory not found: {document_id}")
            return False

        except Exception as e:
            logger.error(f"Failed to delete document {document_id}: {e}")
            raise StorageError(f"Failed to delete document: {e}", document_id)

    async def document_exists(self, document_id: str) -> bool:
        """Checks if a document exists in the local storage."""
        return self._metadata_path(document_id).exists()

    async def get_document_summary(self, document_id: str) -> Optional[str]:
        """Retrieves a document's summary from the local storage."""
        try:
            metadata_path = self._metadata_path(document_id)
            if not metadata_path.exists():
                return None
            with open(metadata_path, 'r') as f:
                metadata = json.load(f)
            return metadata.get('summary')

        except Exception as e:
            logger.error(f"Failed to get summary for {document_id}: {e}")
            return None

    async def update_document_summary(self, document_id: str, summary: str) -> bool:
        """Updates a document's summary in the local storage."""
        try:
            metadata_path = self._metadata_path(document_id)
            if not metadata_path.exists():
                return False

            with open(metadata_path, 'r') as f:
                metadata = json.load(f)

            metadata['summary'] = summary
            metadata['updated_at'] = datetime.now().isoformat()

            with open(metadata_path, 'w') as f:
                json.dump(metadata, f, indent=2)

            logger.info(f"Updated summary for document {document_id}")
            return True

        except Exception as e:
            logger.error(f"Failed to update summary for {document_id}: {e}")
            return False

    async def get_all_documents(self) -> List[Document]:
        """Retrieves all documents from the local storage."""
        try:
            doc_ids = [d.name for d in self.base_path.iterdir() if d.is_dir()]
            return [doc for doc_id in doc_ids if (doc := await self.get_document(doc_id))]
        except Exception as e:
            logger.error(f"Failed to get all documents: {e}")
            raise StorageError(f"Failed to get all documents: {e}")

    async def get_all_pages(self) -> List[Page]:
        """Retrieves all pages from all documents in the local storage."""
        try:
            all_documents = await self.get_all_documents()
            return [page for doc in all_documents for page in doc.pages]
        except Exception as e:
            logger.error(f"Failed to get all pages: {e}")
            raise StorageError(f"Failed to get all pages: {e}")

    def get_storage_stats(self) -> Dict[str, Any]:
        """Retrieves statistics about the local storage."""
        try:
            total_size = sum(f.stat().st_size for f in self.base_path.glob('**/*') if f.is_file())
            doc_dirs = [d for d in self.base_path.iterdir() if d.is_dir()]
            total_pages = sum(len(list((d / 'pages').glob('page_*.jpg'))) for d in doc_dirs)

            return {
                'backend': 'LocalStorage',
                'base_path': str(self.base_path),
                'total_documents': len(doc_dirs),
                'total_pages': total_pages,
                'total_size_bytes': total_size,
                'total_size_mb': round(total_size / (1024 * 1024), 2),
                'features': ['local_storage', 'metadata', 'page_images']
            }
        except Exception as e:
            logger.error(f"Failed to get storage stats: {e}")
            return {'backend': 'LocalStorage', 'error': str(e)}

    # Helper methods
    async def _store_page_images(self, document: Document, pages_dir: Path) -> List[Page]:
        stored_pages = []
        for page in document.pages:
            if os.path.exists(page.image_path):
                dest_path = pages_dir / f"page_{page.page_number:03d}.jpg"
                await asyncio.to_thread(shutil.copy2, page.image_path, dest_path)
                stored_pages.append(Page(
                    page_number=page.page_number,
                    image_path=str(dest_path),
                    metadata=page.metadata,
                    document_name=page.document_name,
                    document_id=page.document_id
                ))
            else:
                logger.warning(f"Page image not found: {page.image_path}")
        return stored_pages

    def _create_document_metadata(self, document: Document, stored_pages: List[Page]) -> Dict[str, Any]:
        return {
            "id": document.id,
            "name": document.name,
            "summary": document.summary,
            "status": document.status.value,
            "page_count": len(stored_pages),
            "pages": [page.__dict__ for page in stored_pages],
            "metadata": document.metadata,
            "created_at": document.created_at.isoformat(),
            "updated_at": datetime.now().isoformat()
        }

    def _reconstruct_document(self, metadata: Dict[str, Any]) -> Document:
        pages = [Page(**page_data) for page_data in metadata.get('pages', [])]
        return Document(
            id=metadata['id'],
            name=metadata['name'],
            pages=pages,
            summary=metadata.get('summary'),
            metadata=metadata.get('metadata', {}),
            created_at=datetime.fromisoformat(metadata['created_at'])
        )

    def _extract_document_info(self, metadata: Dict[str, Any]) -> Dict[str, Any]:
        return {
            'id': metadata['id'],
            'name': metadata['name'],
            'summary': metadata.get('summary'),
            'page_count': metadata.get('page_count', 0),
            'created_at': metadata['created_at'],
            'updated_at': metadata.get('updated_at'),
            'status': metadata.get('status', 'unknown')
        }