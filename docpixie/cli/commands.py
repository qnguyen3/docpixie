"""
Command handling for the DocPixie CLI.

This module provides the `CommandHandler` class, which is responsible for
processing all slash commands (e.g., `/new`, `/help`) entered by the user in
the CLI application.
"""

from typing import TYPE_CHECKING, Optional
from pathlib import Path
from docpixie import DocPixie
from .state_manager import AppStateManager
from .widgets import (
    ConversationManagerDialog, ModelSelectorDialog, DocumentManagerDialog,
    ChatArea
)

if TYPE_CHECKING:
    from .app import DocPixieTUI


class CommandHandler:
    """
    Handles all slash commands for the CLI application.

    This class centralizes the logic for interpreting and executing user
    commands, acting as a bridge between the main application, the state
    manager, and the various dialogs and widgets.

    Attributes:
        app: The main `DocPixieTUI` application instance.
        state_manager: The application's state manager.
    """

    def __init__(self, app: 'DocPixieTUI', state_manager: AppStateManager):
        """
        Initializes the CommandHandler.

        Args:
            app: The main `DocPixieTUI` application instance.
            state_manager: The application's state manager.
        """
        self.app = app
        self.state_manager = state_manager

    async def handle_command(self, command: str) -> None:
        """
        Handles the execution of a given slash command.

        Args:
            command: The command string entered by the user.
        """
        chat_log = self.app.query_one("#chat-log", ChatArea)
        command_map = {
            "/exit": self._handle_exit_command,
            "/new": self._handle_new_command,
            "/clear": self._handle_clear_command,
            "/save": self._handle_save_command,
            "/conversations": self._handle_conversations_command,
            "/model": self._handle_model_command,
            "/documents": self._handle_documents_command,
            "/help": self._handle_help_command,
        }
        handler = command_map.get(command)
        if handler:
            await handler(chat_log)
        else:
            chat_log.write(f"[warning]Unknown command: {command}[/warning]\nType /help for available commands\n\n")

    async def _handle_exit_command(self, chat_log: ChatArea) -> None:
        """Handles the /exit command."""
        self.state_manager.save_current_conversation()
        self.app.exit()

    async def _handle_new_command(self, chat_log: ChatArea) -> None:
        """Handles the /new command."""
        self.state_manager.save_current_conversation()
        self.state_manager.create_new_conversation()
        self.state_manager.clear_task_plan()
        chat_log.clear()
        self.app.show_welcome_message()
        chat_log.write("[green bold]●[/green bold] Started new conversation\n\n")
        self.app.query_one("#status-label").update(self.state_manager.get_status_text())

    async def _handle_clear_command(self, chat_log: ChatArea) -> None:
        """Handles the /clear command."""
        self.state_manager.clear_task_plan()
        chat_log.clear()
        self.app.show_welcome_message()

    async def _handle_save_command(self, chat_log: ChatArea) -> None:
        """Handles the /save command."""
        if self.state_manager.current_conversation_id and self.state_manager.conversation_history:
            self.state_manager.save_current_conversation()
            chat_log.write("[green bold]●[/green bold] Conversation saved!\n\n")
        else:
            chat_log.write("[warning]No conversation to save[/warning]\n\n")

    async def _handle_conversations_command(self, chat_log: ChatArea) -> None:
        """Handles the /conversations command."""
        await self.app.push_screen(ConversationManagerDialog(self.state_manager.current_conversation_id))

    async def _handle_model_command(self, chat_log: ChatArea) -> None:
        """Handles the /model command."""
        await self.app.push_screen(ModelSelectorDialog())

    async def _handle_documents_command(self, chat_log: ChatArea) -> None:
        """Handles the /documents command."""
        await self.app.push_screen(DocumentManagerDialog(self.state_manager.documents_folder, self.app.docpixie))

    async def _handle_help_command(self, chat_log: ChatArea) -> None:
        """Handles the /help command."""
        chat_log.write("\n[bold]Available Commands:[/bold]\n"
                       "  /new          - Start a new conversation (Ctrl+N)\n"
                       "  /conversations - Switch between conversations (Ctrl+L)\n"
                       "  /save         - Save current conversation\n"
                       "  /clear        - Clear the chat display\n"
                       "  /model        - Configure AI models (Ctrl+O)\n"
                       "  /documents    - Manage and index documents (Ctrl+D)\n"
                       "  /help         - Show this help message\n"
                       "  /exit         - Exit the program (Ctrl+Q)\n\n"
                       "[dim]Press Ctrl+/ to open command palette[/dim]\n\n")