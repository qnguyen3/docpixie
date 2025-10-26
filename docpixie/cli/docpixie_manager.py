"""
DocPixie integration manager for the CLI application.

This module provides the `DocPixieManager` class, which acts as a bridge
between the Textual UI and the core `DocPixie` library. It handles the
initialization of the `DocPixie` instance, document management, and query
processing.
"""

import asyncio
from typing import TYPE_CHECKING, Optional, Any, Callable
from pathlib import Path

from docpixie import DocPixie, ConversationMessage
from docpixie.core.config import DocPixieConfig
from docpixie.models.document import Document

from .config import get_config_manager
from .state_manager import AppStateManager
from .widgets import ChatArea, DocumentManagerDialog

if TYPE_CHECKING:
    from .app import DocPixieTUI


class DocPixieManager:
    """
    Manages the `DocPixie` instance and all related operations for the CLI.

    Attributes:
        app: The main `DocPixieTUI` application instance.
        state_manager: The application's state manager.
        config_manager: The application's configuration manager.
        docpixie: An optional instance of the `DocPixie` main class.
    """

    def __init__(self, app: 'DocPixieTUI', state_manager: AppStateManager):
        """
        Initializes the `DocPixieManager`.

        Args:
            app: The main `DocPixieTUI` application instance.
            state_manager: The application's state manager.
        """
        self.app = app
        self.state_manager = state_manager
        self.config_manager = get_config_manager()
        self.docpixie: Optional[DocPixie] = None

    async def create_docpixie_instance(self) -> bool:
        """
        Creates an instance of the `DocPixie` class based on the current configuration.

        Returns:
            `True` if the instance was created successfully, `False` otherwise.
        """
        try:
            if not (api_key := self.config_manager.get_api_key()):
                return False
            text_model, vision_model = self.config_manager.get_models()
            config = DocPixieConfig(
                provider="openrouter", model=text_model, vision_model=vision_model,
                storage_type="local", local_storage_path="./.docpixie/documents",
                openrouter_api_key=api_key, jpeg_quality=85, max_pages_per_task=4
            )
            self.docpixie = DocPixie(config=config)
            self.app.docpixie = self.docpixie
            return True
        except Exception as e:
            try:
                self.app.query_one("#chat-log", ChatArea).write(f"[error]❌ Failed to create DocPixie instance: {e}[/error]")
            except Exception:
                pass
            return False

    async def initialize_docpixie(self, show_welcome: bool = True) -> None:
        """
        Initializes the DocPixie instance and the application state.

        This method orchestrates the startup sequence, including creating the
        `DocPixie` instance, checking for documents, and loading the initial
        conversation.

        Args:
            show_welcome: Whether to show the welcome message after initialization.
        """
        chat_log = self.app.query_one("#chat-log", ChatArea)
        if not await self.create_docpixie_instance():
            chat_log.write("[error]❌ No API key configured. Please restart and configure.[/error]")
            return
        try:
            await self.check_and_prompt_for_documents()
            await self.load_or_create_conversation()
            if show_welcome:
                self.app.show_welcome_message()
            if self.state_manager.current_conversation_id and self.state_manager.conversation_history:
                chat_log.add_static_text("[dim]━━━ Restored previous conversation ━━━[/dim]\n\n")
                for msg in self.state_manager.conversation_history:
                    chat_log.add_user_message(msg.content) if msg.role == "user" else chat_log.add_assistant_message(msg.content)
                chat_log.add_static_text("[dim]━━━ Continue your conversation below ━━━[/dim]\n\n")
        except Exception as e:
            chat_log.write(f"[error]❌ Failed to initialize: {e}[/error]")

    async def switch_models(self) -> None:
        """
        Re-creates the DocPixie instance when the models are switched.

        This is necessary because the model configuration is set at the time
        of `DocPixie` instantiation.
        """
        await self.create_docpixie_instance()

    async def check_and_prompt_for_documents(self) -> None:
        """
        Checks for documents in the local `documents` folder.

        If new documents are found or if no documents are present, it prompts
        the user to manage them by opening the `DocumentManagerDialog`.
        """
        chat_log = self.app.query_one("#chat-log", ChatArea)
        if not self.state_manager.documents_folder.exists():
            self.state_manager.documents_folder.mkdir(parents=True)
            chat_log.write(f"[green bold]●[/green bold] Created documents folder: {self.state_manager.documents_folder.absolute()}\n")
            chat_log.write("[blue bold]●[/blue bold] Add PDF files to the ./documents folder or use /documents to manage them.\n")
            await self.app.push_screen(DocumentManagerDialog(self.state_manager.documents_folder, self.docpixie))
            return

        self.state_manager.clear_documents()
        try:
            existing_docs = await self.docpixie.list_documents()
            indexed_names = {doc['name'] for doc in existing_docs}
            for doc_meta in existing_docs:
                if doc := await self.docpixie.get_document(doc_meta['id']):
                    self.state_manager.add_document(doc)
        except Exception as e:
            indexed_names = set()
            chat_log.write(f"[dim]Note: Could not load existing documents: {e}[/dim]\n")

        pdf_files = list(self.state_manager.documents_folder.glob("*.pdf"))
        if not pdf_files or any(pdf.stem not in indexed_names for pdf in pdf_files):
            await self.app.push_screen(DocumentManagerDialog(self.state_manager.documents_folder, self.docpixie))

    async def load_or_create_conversation(self) -> None:
        """Loads the last active conversation or creates a new one."""
        try:
            if last_id := self.state_manager.get_last_conversation_id():
                if self.state_manager.load_conversation(last_id):
                    self.app.query_one("#status-label").update(self.state_manager.get_status_text())
                    return
            self.state_manager.create_new_conversation()
            self.app.query_one("#status-label").update(self.state_manager.get_status_text())
        except Exception as e:
            print(f"Error loading conversation: {e}")
            self.state_manager.set_current_conversation(None)

    async def process_query(self, query: str, task_callback: Optional[Callable] = None) -> None:
        """
        Processes a user query and displays the results in the chat area.

        Args:
            query: The user's query string.
            task_callback: An optional callback function to receive real-time
                updates on the agent's task progress.
        """
        chat_log = self.app.query_one("#chat-log", ChatArea)
        if not self.docpixie:
            chat_log.write("[error]❌ DocPixie not initialized[/error]\n")
            return
        if not self.state_manager.has_documents():
            chat_log.write("[warning]⚠️ No documents indexed yet. Use /documents to add and index documents first.[/warning]\n")
            return

        self.state_manager.set_processing(True)
        try:
            chat_log.show_processing_status()
            result = await asyncio.to_thread(
                self.docpixie.query_sync, query, conversation_history=self.state_manager.conversation_history, task_callback=task_callback
            )
            chat_log.add_assistant_message(result.answer)
            self._display_query_metadata(chat_log, result)
            self.state_manager.add_conversation_message(ConversationMessage(role="user", content=query))
            self.state_manager.add_conversation_message(ConversationMessage(role="assistant", content=result.answer, cost=getattr(result, 'total_cost', 0.0) or 0.0))
            self.state_manager.limit_conversation_history()
            self.state_manager.save_current_conversation()
            self.app.query_one("#status-label").update(self.state_manager.get_status_text())
        except Exception as e:
            chat_log.write(f"[red bold]●[/red bold] Error: {e}\n\n")
        finally:
            self.state_manager.set_processing(False)

    def _display_query_metadata(self, chat_log: ChatArea, result: Any) -> None:
        """Displays metadata from the query result in the chat log."""
        if pages_by_doc := getattr(result, 'get_pages_by_document', lambda: None)():
            chat_log.write("[dim]Analyzed documents:[/dim]\n")
            for doc_name, page_nums in pages_by_doc.items():
                chat_log.write(f"[dim]  • {doc_name}: Pages {', '.join(map(str, page_nums))}[/dim]\n")
        elif page_numbers := getattr(result, 'page_numbers', None):
            chat_log.write(f"[dim]Analyzed pages: {page_numbers}[/dim]\n")

        if proc_time := getattr(result, 'processing_time', 0.0) > 0:
            chat_log.write(f"[dim]Processing time: {proc_time:.2f}s[/dim]\n")

        cost = getattr(result, 'total_cost', 0.0) or 0.0
        chat_log.write(f"[dim]Cost: ${cost:.6f if cost < 0.01 else f'{cost:.4f}'}[/dim]\n\n")

    def delete_document_sync(self, document_id: str) -> bool:
        """
        Synchronously deletes a document.

        Args:
            document_id: The ID of the document to delete.

        Returns:
            `True` if deletion was successful, `False` otherwise.
        """
        return self.docpixie.delete_document_sync(document_id) if self.docpixie else False
