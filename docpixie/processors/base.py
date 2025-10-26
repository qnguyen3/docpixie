"""
Base processor interface for document processing.

This module defines the abstract base class for document processors in
DocPixie. It establishes a common interface for handling different file types
and converting them into a standardized `Document` object.
"""

from abc import ABC, abstractmethod
from typing import List, Optional
from pathlib import Path
import logging

from ..models.document import Document, Page
from ..core.config import DocPixieConfig

logger = logging.getLogger(__name__)


class BaseProcessor(ABC):
    """
    An abstract base class for document processors.

    This class defines the core interface for processing various file types
    (e.g., PDF, images) and converting them into a structured `Document` format
    that can be used by the rest of the DocPixie system.

    Attributes:
        config: The DocPixie configuration object.
    """

    def __init__(self, config: DocPixieConfig):
        """
        Initializes the BaseProcessor.

        Args:
            config: The DocPixie configuration object.
        """
        self.config = config

    @abstractmethod
    def supports(self, file_path: str) -> bool:
        """
        Checks if this processor can handle the given file type.

        Args:
            file_path: The path to the file.

        Returns:
            `True` if the processor supports the file type, `False` otherwise.
        """
        pass

    @abstractmethod
    async def process(self, file_path: str, document_id: Optional[str] = None) -> Document:
        """
        Processes a document file and converts it into a `Document` object.

        Args:
            file_path: The path to the document file.
            document_id: An optional custom ID for the document.

        Returns:
            A `Document` object containing the processed pages.
        """
        pass

    def get_supported_extensions(self) -> List[str]:
        """
        Returns a list of file extensions supported by this processor.

        Returns:
            A list of strings, each representing a supported file extension.
        """
        return []

    def _create_document(
        self,
        file_path: str,
        pages: List[Page],
        document_id: Optional[str] = None
    ) -> Document:
        """
        Creates a `Document` object from a list of processed pages.

        Args:
            file_path: The path to the original document file.
            pages: A list of `Page` objects.
            document_id: An optional custom document ID.

        Returns:
            A new `Document` object.
        """
        document_name = Path(file_path).stem
        return Document(
            id=document_id or self._generate_document_id(file_path),
            name=document_name,
            pages=pages,
            metadata={
                'original_file': file_path,
                'processor': self.__class__.__name__,
                'file_size': Path(file_path).stat().st_size if Path(file_path).exists() else 0
            }
        )

    def _generate_document_id(self, file_path: str) -> str:
        """
        Generates a unique document ID based on the file path.

        Args:
            file_path: The path to the document file.

        Returns:
            A unique MD5 hash of the file path.
        """
        import hashlib
        return hashlib.md5(file_path.encode()).hexdigest()

    def _validate_file(self, file_path: str) -> None:
        """
        Validates that a file exists, is a file, and is not empty.

        Args:
            file_path: The path to the file.

        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If the path is not a file or if the file is empty.
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        if not path.is_file():
            raise ValueError(f"Path is not a file: {file_path}")
        if path.stat().st_size == 0:
            raise ValueError(f"File is empty: {file_path}")


class ProcessingError(Exception):
    """
    A custom exception raised for errors that occur during document processing.

    Attributes:
        file_path: The path to the file being processed.
        page_number: The page number where the error occurred, if applicable.
    """

    def __init__(self, message: str, file_path: str, page_number: Optional[int] = None):
        """
        Initializes the ProcessingError.

        Args:
            message: The error message.
            file_path: The path to the file being processed.
            page_number: The optional page number where the error occurred.
        """
        self.file_path = file_path
        self.page_number = page_number
        super().__init__(message)