"""
PyMuPDF-based PDF processor.

This module provides a high-performance PDF processor that uses the PyMuPDF
library to rasterize PDF pages into images. It serves as a more efficient
alternative to `pdf2image`.
"""

import asyncio
import logging
from typing import List, Optional, Tuple
from pathlib import Path
import tempfile
import os
import io

from PIL import Image
import fitz  # PyMuPDF

from .base import BaseProcessor, ProcessingError
from ..models.document import Document, Page, DocumentStatus
from ..core.config import DocPixieConfig

logger = logging.getLogger(__name__)


class PDFProcessor(BaseProcessor):
    """
    A PDF processor that uses PyMuPDF for rendering pages.

    This class implements the `BaseProcessor` interface to handle PDF files. It
    iterates through the pages of a PDF, renders each one as an image, and
    creates a `Document` object containing these pages.

    Attributes:
        SUPPORTED_EXTENSIONS: A list of supported file extensions (only '.pdf').
        temp_dir: The temporary directory for storing rendered page images.
    """

    SUPPORTED_EXTENSIONS = ['.pdf']

    def __init__(self, config: DocPixieConfig):
        """
        Initializes the PDFProcessor.

        Args:
            config: The DocPixie configuration object.
        """
        super().__init__(config)
        self.temp_dir = None

    def supports(self, file_path: str) -> bool:
        """Checks if the given file is a PDF."""
        return Path(file_path).suffix.lower() in self.SUPPORTED_EXTENSIONS

    def get_supported_extensions(self) -> List[str]:
        """Returns the list of supported file extensions."""
        return self.SUPPORTED_EXTENSIONS.copy()

    async def process(self, file_path: str, document_id: Optional[str] = None) -> Document:
        """
        Processes a PDF file into a `Document` with multiple pages.

        Args:
            file_path: The path to the PDF file.
            document_id: An optional custom ID for the document.

        Returns:
            A `Document` object with its pages populated from the PDF.

        Raises:
            ProcessingError: If the PDF processing fails.
        """
        self._validate_file(file_path)
        logger.info(f"Processing PDF: {file_path}")

        try:
            self.temp_dir = tempfile.mkdtemp(prefix="docpixie_pdf_")
            pages = await asyncio.to_thread(self._process_pdf_sync, file_path)
            document = self._create_document(file_path, pages, document_id)
            document.status = DocumentStatus.COMPLETED
            for page in document.pages:
                page.document_name = document.name
                page.document_id = document.id
            logger.info(f"Successfully processed PDF: {len(pages)} pages")
            return document

        except Exception as e:
            logger.error(f"Failed to process PDF {file_path}: {e}")
            if self.temp_dir and os.path.exists(self.temp_dir):
                import shutil
                shutil.rmtree(self.temp_dir, ignore_errors=True)
            raise ProcessingError(f"PDF processing failed: {e}", file_path)

    def _process_pdf_sync(self, file_path: str) -> List[Page]:
        """
        Performs the synchronous processing of the PDF file.

        Args:
            file_path: The path to the PDF file.

        Returns:
            A list of `Page` objects, one for each page in the PDF.

        Raises:
            ProcessingError: If the PDF is invalid or a page fails to process.
        """
        pages = []
        try:
            pdf_doc = fitz.open(file_path)
            logger.info(f"Processing {pdf_doc.page_count} pages from PDF")
            for page_num in range(pdf_doc.page_count):
                try:
                    page = pdf_doc[page_num]
                    matrix = fitz.Matrix(self.config.pdf_render_scale, self.config.pdf_render_scale)
                    pix = page.get_pixmap(matrix=matrix, alpha=False)
                    img = Image.open(io.BytesIO(pix.tobytes("ppm")))
                    optimized_img = self._optimize_image(img)

                    page_image_path = os.path.join(self.temp_dir, f"page_{page_num + 1:03d}.jpg")
                    optimized_img.save(
                        page_image_path, 'JPEG', quality=self.config.jpeg_quality, optimize=True
                    )
                    pages.append(Page(
                        page_number=page_num + 1,
                        image_path=page_image_path,
                        metadata={
                            'width': pix.width,
                            'height': pix.height,
                            'file_size': os.path.getsize(page_image_path)
                        }
                    ))
                except Exception as e:
                    logger.error(f"Failed to process page {page_num + 1}: {e}")
                    raise ProcessingError(f"Failed to process page {page_num + 1}: {e}", file_path, page_num + 1)
            pdf_doc.close()
            return pages
        except (fitz.FileDataError, fitz.FileNotFoundError) as e:
            raise ProcessingError(f"Invalid or not found PDF file: {e}", file_path)
        except Exception as e:
            raise ProcessingError(f"Unexpected error processing PDF: {e}", file_path)

    def _optimize_image(self, img: Image.Image) -> Image.Image:
        """
        Optimizes a rendered page image.

        Args:
            img: The PIL `Image` object of the rendered page.

        Returns:
            The optimized PIL `Image` object.
        """
        if img.mode != 'RGB':
            img = img.convert('RGB')

        max_width, max_height = self.config.pdf_max_image_size
        if img.width > max_width or img.height > max_height:
            ratio = min(max_width / img.width, max_height / img.height)
            new_size = (int(img.width * ratio), int(img.height * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
            logger.debug(f"Resized image to {new_size[0]}x{new_size[1]}")
        return img

    def create_thumbnail(self, image_path: str) -> str:
        """
        Creates a thumbnail for a rendered page image.

        Args:
            image_path: The path to the page image.

        Returns:
            The path to the thumbnail, or the original path on failure.
        """
        try:
            with Image.open(image_path) as img:
                thumbnail = img.copy()
                thumbnail.thumbnail(self.config.thumbnail_size, Image.Resampling.LANCZOS)
                thumb_path = image_path.replace('.jpg', '_thumb.jpg')
                thumbnail.save(thumb_path, 'JPEG', quality=85, optimize=True)
                return thumb_path
        except Exception as e:
            logger.error(f"Failed to create thumbnail for {image_path}: {e}")
            return image_path

    def get_pdf_metadata(self, file_path: str) -> dict:
        """
        Extracts metadata from a PDF file.

        Args:
            file_path: The path to the PDF file.

        Returns:
            A dictionary containing the PDF's metadata.
        """
        try:
            with fitz.open(file_path) as pdf_doc:
                return {
                    **pdf_doc.metadata,
                    'page_count': pdf_doc.page_count
                }
        except Exception as e:
            logger.error(f"Failed to extract PDF metadata: {e}")
            return {}