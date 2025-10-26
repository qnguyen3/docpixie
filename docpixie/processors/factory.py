"""
A factory for creating and managing document processors.

This module provides a `ProcessorFactory` class that is responsible for
instantiating the correct document processor based on the file type. It
maintains a mapping of file extensions to processor classes and allows for
the registration of custom processors.
"""

from typing import Optional, Dict, Type
from pathlib import Path
import logging

from .base import BaseProcessor
from .pdf import PDFProcessor
from .image import ImageProcessor
from ..core.config import DocPixieConfig

logger = logging.getLogger(__name__)


class ProcessorFactory:
    """
    A factory class for creating document processors.

    This class provides an interface to get the appropriate processor for a
    given file type. It automatically maps file extensions to the registered
    processor classes.

    Attributes:
        config: The DocPixie configuration object.
    """

    def __init__(self, config: DocPixieConfig):
        """
        Initializes the ProcessorFactory.

        Args:
            config: The DocPixie configuration object.
        """
        self.config = config
        self._processors: Dict[str, Type[BaseProcessor]] = {
            'pdf': PDFProcessor,
            'image': ImageProcessor
        }
        self._extension_map: Dict[str, str] = {}
        self._build_extension_map()

    def _build_extension_map(self):
        """Builds the mapping from file extensions to processor types."""
        for processor_type, processor_class in self._processors.items():
            processor = processor_class(self.config)
            for ext in processor.get_supported_extensions():
                self._extension_map[ext.lower()] = processor_type
        logger.debug(f"Built extension map: {self._extension_map}")

    def get_processor(self, file_path: str) -> BaseProcessor:
        """
        Gets the appropriate processor for a given file.

        Args:
            file_path: The path to the file.

        Returns:
            An instance of the appropriate `BaseProcessor` subclass.

        Raises:
            ValueError: If the file type is not supported or the file has no
                extension.
        """
        file_extension = Path(file_path).suffix.lower()
        if not file_extension:
            raise ValueError(f"File has no extension: {file_path}")

        processor_type = self._extension_map.get(file_extension)
        if not processor_type:
            supported_exts = list(self._extension_map.keys())
            raise ValueError(
                f"Unsupported file type '{file_extension}'. "
                f"Supported extensions: {supported_exts}"
            )

        processor_class = self._processors[processor_type]
        processor = processor_class(self.config)
        logger.debug(f"Selected {processor_class.__name__} for {file_path}")
        return processor

    def supports_file(self, file_path: str) -> bool:
        """
        Checks if a given file type is supported.

        Args:
            file_path: The path to the file.

        Returns:
            `True` if the file type is supported, `False` otherwise.
        """
        file_extension = Path(file_path).suffix.lower()
        return file_extension in self._extension_map

    def get_supported_extensions(self) -> Dict[str, str]:
        """
        Gets a dictionary of all supported extensions and their processor types.

        Returns:
            A dictionary mapping file extensions to processor type names.
        """
        return self._extension_map.copy()

    def register_processor(self, processor_type: str, processor_class: Type[BaseProcessor]):
        """
        Registers a new custom processor.

        Args:
            processor_type: A unique identifier for the processor.
            processor_class: The processor class to register, which must be a
                subclass of `BaseProcessor`.
        """
        self._processors[processor_type] = processor_class
        processor = processor_class(self.config)
        for ext in processor.get_supported_extensions():
            self._extension_map[ext.lower()] = processor_type
        logger.info(f"Registered custom processor: {processor_type}")

    def list_processors(self) -> Dict[str, Type[BaseProcessor]]:
        """
        Gets a dictionary of all registered processors.

        Returns:
            A dictionary mapping processor type names to their classes.
        """
        return self._processors.copy()

    def create_processor(self, processor_type: str) -> Optional[BaseProcessor]:
        """
        Creates a processor instance by its type name.

        Args:
            processor_type: The type of processor to create.

        Returns:
            An instance of the processor, or `None` if the type is not found.
        """
        processor_class = self._processors.get(processor_type)
        return processor_class(self.config) if processor_class else None