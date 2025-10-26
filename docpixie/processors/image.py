"""
Image processor for direct image files.

This module provides a processor for handling various image formats, such as
JPG, PNG, and WebP. It processes a single image file into a one-page
`Document` object.
"""

import asyncio
import logging
import tempfile
import os
from typing import List, Optional
from pathlib import Path

from PIL import Image

from .base import BaseProcessor, ProcessingError
from ..models.document import Document, Page, DocumentStatus
from ..core.config import DocPixieConfig

logger = logging.getLogger(__name__)


class ImageProcessor(BaseProcessor):
    """
    A processor for handling various image file formats.

    This class implements the `BaseProcessor` interface to process image files.
    It converts a single image into a one-page `Document`, optimizing the image
    for storage and analysis by converting it to JPEG, resizing if necessary,
    and handling transparency.

    Attributes:
        SUPPORTED_EXTENSIONS: A list of supported image file extensions.
        temp_dir: The temporary directory used for storing processed images.
    """

    SUPPORTED_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tiff', '.tif']

    def __init__(self, config: DocPixieConfig):
        """
        Initializes the ImageProcessor.

        Args:
            config: The DocPixie configuration object.
        """
        super().__init__(config)
        self.temp_dir = None

    def supports(self, file_path: str) -> bool:
        """Checks if the given file is a supported image format."""
        return Path(file_path).suffix.lower() in self.SUPPORTED_EXTENSIONS

    def get_supported_extensions(self) -> List[str]:
        """Returns the list of supported image file extensions."""
        return self.SUPPORTED_EXTENSIONS.copy()

    async def process(self, file_path: str, document_id: Optional[str] = None) -> Document:
        """
        Processes an image file into a single-page `Document`.

        Args:
            file_path: The path to the image file.
            document_id: An optional custom ID for the document.

        Returns:
            A `Document` object containing a single page representing the image.

        Raises:
            ProcessingError: If the image processing fails.
        """
        self._validate_file(file_path)
        logger.info(f"Processing image: {file_path}")

        try:
            self.temp_dir = tempfile.mkdtemp(prefix="docpixie_img_")
            page = await asyncio.to_thread(self._process_image_sync, file_path)
            document = self._create_document(file_path, [page], document_id)
            document.status = DocumentStatus.COMPLETED
            for page in document.pages:
                page.document_name = document.name
                page.document_id = document.id
            logger.info(f"Successfully processed image: {file_path}")
            return document

        except Exception as e:
            logger.error(f"Failed to process image {file_path}: {e}")
            if self.temp_dir and os.path.exists(self.temp_dir):
                import shutil
                shutil.rmtree(self.temp_dir, ignore_errors=True)
            raise ProcessingError(f"Image processing failed: {e}", file_path)

    def _process_image_sync(self, file_path: str) -> Page:
        """
        Performs the synchronous processing of the image file.

        Args:
            file_path: The path to the image file.

        Returns:
            A `Page` object representing the processed image.

        Raises:
            ProcessingError: If the image cannot be identified or processed.
        """
        try:
            with Image.open(file_path) as img:
                original_width, original_height = img.size
                optimized_img = self._optimize_image(img)

                output_path = os.path.join(self.temp_dir, "page_001.jpg")
                optimized_img.save(
                    output_path, 'JPEG', quality=self.config.jpeg_quality, optimize=True
                )

                final_width, final_height = optimized_img.size
                file_size = os.path.getsize(output_path)

                return Page(
                    page_number=1,
                    image_path=output_path,
                    metadata={
                        'original_width': original_width,
                        'original_height': original_height,
                        'final_width': final_width,
                        'final_height': final_height,
                        'file_size': file_size,
                        'original_format': img.format
                    }
                )
        except Image.UnidentifiedImageError as e:
            raise ProcessingError(f"Unrecognized image format: {e}", file_path)
        except Exception as e:
            raise ProcessingError(f"Failed to process image: {e}", file_path)

    def _optimize_image(self, img: Image.Image) -> Image.Image:
        """
        Optimizes an image for storage and processing.

        This involves converting the image to RGB, handling transparency, and
        resizing if it exceeds the configured maximum dimensions.

        Args:
            img: The PIL `Image` object to optimize.

        Returns:
            The optimized PIL `Image` object.
        """
        if img.mode != 'RGB':
            if img.mode in ('RGBA', 'LA', 'P'):
                rgb_img = Image.new('RGB', img.size, (255, 255, 255))
                if img.mode == 'RGBA' or (img.mode == 'P' and 'transparency' in img.info):
                    img = img.convert('RGBA')
                    rgb_img.paste(img, mask=img.split()[-1])
                else:
                    rgb_img.paste(img)
                img = rgb_img
            else:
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
        Creates a thumbnail for an image.

        Args:
            image_path: The path to the image file.

        Returns:
            The path to the created thumbnail, or the original image path if
            thumbnail creation fails.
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

    def get_image_metadata(self, file_path: str) -> dict:
        """
        Extracts metadata from an image file.

        Args:
            file_path: The path to the image file.

        Returns:
            A dictionary containing image metadata.
        """
        try:
            with Image.open(file_path) as img:
                metadata = {
                    'format': img.format,
                    'mode': img.mode,
                    'width': img.width,
                    'height': img.height,
                    'has_transparency': img.mode in ('RGBA', 'LA') or 'transparency' in img.info
                }
                if hasattr(img, '_getexif') and (exif := img._getexif()):
                    metadata['exif'] = exif
                return metadata
        except Exception as e:
            logger.error(f"Failed to extract image metadata: {e}")
            return {}