"""
Document models and data structures for DocPixie.

This module defines the core data structures for representing documents, pages,
and query results within the DocPixie system. These models are simplified
versions of the schemas used in the production DocPixie application.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum
from pathlib import Path
import uuid
from datetime import datetime


class QueryMode(str, Enum):
    """Enumeration for query processing modes."""
    AUTO = "auto"    # Standard adaptive processing


class DocumentStatus(str, Enum):
    """Enumeration for the status of document processing."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class Page:
    """
    Represents a single page of a document.

    Attributes:
        page_number: The one-based index of the page within the document.
        image_path: The file path to the image representation of the page.
        metadata: A dictionary for storing any additional page-specific data.
        document_name: The name of the document this page belongs to.
        document_id: The unique identifier of the document this page belongs to.
    """
    page_number: int
    image_path: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    document_name: Optional[str] = None
    document_id: Optional[str] = None
    
    def __post_init__(self):
        """Validates the page data after initialization."""
        if self.page_number <= 0:
            raise ValueError("Page number must be positive")
        if not self.image_path:
            raise ValueError("Image path is required")


@dataclass 
class Document:
    """
    Represents a processed document, including its pages and metadata.

    Attributes:
        id: A unique identifier for the document.
        name: The name of the document.
        pages: A list of `Page` objects that make up the document.
        summary: A text summary of the document's content.
        status: The current processing status of the document.
        metadata: A dictionary for storing any additional document-level data.
        created_at: The timestamp when the document was created.
    """
    id: str
    name: str
    pages: List[Page]
    summary: Optional[str] = None
    status: DocumentStatus = DocumentStatus.PENDING
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    
    def __post_init__(self):
        """
        Generates a unique ID if not provided and validates the document data.
        """
        if not self.id:
            self.id = str(uuid.uuid4())
        if not self.name:
            raise ValueError("Document name is required")
        if not isinstance(self.pages, list):
            raise ValueError("Pages must be a list")
    
    @property
    def page_count(self) -> int:
        """Returns the total number of pages in the document."""
        return len(self.pages)
    
    
    def get_page(self, page_number: int) -> Optional[Page]:
        """
        Retrieves a specific page from the document by its page number.

        Args:
            page_number: The number of the page to retrieve.

        Returns:
            The `Page` object if found, otherwise `None`.
        """
        for page in self.pages:
            if page.page_number == page_number:
                return page
        return None
    
    def get_pages_range(self, start: int, end: int) -> List[Page]:
        """
        Retrieves a list of pages within a specified range (inclusive).

        Args:
            start: The starting page number.
            end: The ending page number.

        Returns:
            A list of `Page` objects within the specified range.
        """
        return [p for p in self.pages if start <= p.page_number <= end]


@dataclass
class QueryResult:
    """
    Represents the result of a RAG (Retrieval-Augmented Generation) query.

    Attributes:
        query: The original query string.
        answer: The generated answer to the query.
        selected_pages: A list of `Page` objects used to generate the answer.
        mode: The `QueryMode` used for processing the query.
        confidence: A score between 0 and 1 indicating the confidence in the
            answer.
        processing_time: The time taken to process the query, in seconds.
        metadata: A dictionary for storing any additional metadata about the
            query result.
        total_cost: The total monetary cost of all API calls made for this query.
    """
    query: str
    answer: str
    selected_pages: List[Page]
    mode: QueryMode
    confidence: float = 0.0
    processing_time: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)
    total_cost: float = 0.0
    
    def __post_init__(self):
        """Validates the query result data after initialization."""
        if not self.query:
            raise ValueError("Query is required")
        if not self.answer:
            raise ValueError("Answer is required")
        if self.confidence < 0 or self.confidence > 1:
            raise ValueError("Confidence must be between 0 and 1")
    
    @property
    def page_count(self) -> int:
        """Returns the number of pages used to generate the answer."""
        return len(self.selected_pages)
    
    @property
    def page_numbers(self) -> List[int]:
        """Returns a list of the page numbers used to generate the answer."""
        return [p.page_number for p in self.selected_pages]
    
    def get_pages_by_document(self) -> Dict[str, List[int]]:
        """
        Groups the selected pages by their document name.

        Returns:
            A dictionary where keys are document names and values are sorted
            lists of page numbers.
        """
        pages_by_doc = {}
        for page in self.selected_pages:
            doc_name = page.document_name or "Unknown Document"
            if doc_name not in pages_by_doc:
                pages_by_doc[doc_name] = []
            pages_by_doc[doc_name].append(page.page_number)
        
        # Sort page numbers within each document
        for doc_name in pages_by_doc:
            pages_by_doc[doc_name].sort()
        
        return pages_by_doc


@dataclass
class DocumentProcessRequest:
    """
    Represents a request to process a new document.

    Attributes:
        file_path: The path to the document file.
        document_id: An optional custom ID for the document.
        document_name: An optional custom name for the document.
    """
    file_path: str
    document_id: Optional[str] = None
    document_name: Optional[str] = None
    
    def __post_init__(self):
        """Validates the request and sets default values."""
        if not self.file_path or not Path(self.file_path).exists():
            raise FileNotFoundError(f"File not found: {self.file_path}")
        
        if not self.document_name:
            self.document_name = Path(self.file_path).stem
        
        if not self.document_id:
            self.document_id = str(uuid.uuid4())


@dataclass
class QueryRequest:
    """
    Represents a request to query documents.

    Attributes:
        query: The user's question.
        mode: The `QueryMode` to use for the query.
        document_ids: A list of specific document IDs to search. If `None`, all
            documents are searched.
        max_pages: The maximum number of pages to analyze.
        stream: Whether to stream the response.
    """
    query: str
    mode: QueryMode = QueryMode.AUTO
    document_ids: Optional[List[str]] = None
    max_pages: Optional[int] = None
    stream: bool = False
    
    def __post_init__(self):
        """Validates the query request and sets default values."""
        if not self.query.strip():
            raise ValueError("Query cannot be empty")
        
        # Set default max_pages
        if self.max_pages is None:
            self.max_pages = 15  # Use standard page limit