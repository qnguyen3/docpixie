"""
Event handling mixins for the DocPixie CLI.

This module defines several mixin classes that encapsulate the logic for
handling different types of events within the Textual application, such as
command, conversation, model, and document-related events.
"""

from typing import TYPE_CHECKING
from textual import events
from textual.widgets import TextArea, Label
from .widgets import (
    CommandPalette, CommandSelected, CommandAutoComplete,
    ConversationSelected, ConversationDeleted,
    ModelSelected, DocumentRemoved, DocumentsIndexed,
    ChatArea
)

if TYPE_CHECKING:
    from .app import DocPixieTUI


class CommandEventMixin:
    """A mixin for handling command palette and text input events."""

    async def on_text_area_changed(self: 'DocPixieTUI', event: TextArea.Changed) -> None:
        """Handles changes in the text area to show/hide the command palette."""
        if event.text_area.id != "chat-input":
            return
        current_line = event.text_area.text.split('\n')[-1]
        command_palette = self.query_one("#command-palette", CommandPalette)
        if current_line.startswith("/"):
            if not self.state_manager.command_palette_active:
                self.state_manager.command_palette_active = True
                command_palette.show(current_line)
            else:
                command_palette.update_filter(current_line)
        elif self.state_manager.command_palette_active:
            command_palette.hide()
            self.state_manager.command_palette_active = False

    async def on_key(self: 'DocPixieTUI', event: events.Key) -> None:
        """Handles key events for command palette navigation."""
        if self.state_manager.command_palette_active:
            command_palette = self.query_one("#command-palette", CommandPalette)
            if event.key in ("up", "down", "escape", "tab"):
                event.prevent_default()
                if event.key == "up":
                    command_palette.move_selection_up()
                elif event.key == "down":
                    command_palette.move_selection_down()
                elif event.key == "escape":
                    command_palette.hide()
                    self.state_manager.command_palette_active = False
                    self.query_one("#chat-input").clear()
                elif event.key == "tab":
                    if selected := command_palette.get_selected_command():
                        text_area = self.query_one("#chat-input")
                        text_area.text = selected.command
                        text_area.cursor_location = (0, len(selected.command))

    async def on_command_selected(self: 'DocPixieTUI', event: CommandSelected) -> None:
        """Handles a command selection from the palette."""
        self.query_one("#command-palette", CommandPalette).hide()
        self.state_manager.command_palette_active = False
        self.query_one("#chat-input").clear()
        await self.handle_command(event.command)

    async def on_command_auto_complete(self: 'DocPixieTUI', event: CommandAutoComplete) -> None:
        """Handles a command auto-completion event."""
        text_area = self.query_one("#chat-input")
        text_area.text = event.command
        text_area.cursor_location = (0, len(event.command))


class ConversationEventMixin:
    """A mixin for handling conversation-related events."""

    async def on_conversation_selected(self: 'DocPixieTUI', event: ConversationSelected) -> None:
        """Handles a conversation selection from the dialog."""
        if event.conversation_id == "new":
            await self.handle_command("/new")
            return
        chat_log = self.query_one("#chat-log", ChatArea)
        try:
            self.state_manager.save_current_conversation()
            if self.state_manager.load_conversation(event.conversation_id):
                chat_log.clear()
                for msg in self.state_manager.conversation_history:
                    (chat_log.add_user_message if msg.role == "user" else chat_log.add_assistant_message)(msg.content)
                self.query_one("#status-label", Label).update(self.state_manager.get_status_text())
                conv_name = next((c.name for c in self.state_manager.conversation_storage.list_local_conversations() if c.id == event.conversation_id), "Unknown")
                chat_log.write(f"[green bold]●[/green bold] Loaded conversation: {conv_name}\n\n")
            else:
                chat_log.write("[red bold]●[/red bold] Failed to load conversation\n\n")
        except Exception as e:
            chat_log.write(f"[red bold]●[/red bold] Error loading conversation: {e}\n\n")

    async def on_conversation_deleted(self: 'DocPixieTUI', event: ConversationDeleted) -> None:
        """Handles a conversation deletion event."""
        self.query_one("#chat-log", ChatArea).write("[green bold]●[/green bold] Conversation deleted\n\n")


class ModelEventMixin:
    """A mixin for handling model selection events."""

    async def on_model_selected(self: 'DocPixieTUI', event: ModelSelected) -> None:
        """Handles a model selection event."""
        chat_log = self.query_one("#chat-log", ChatArea)
        model_changed = False
        if event.old_text_model and event.text_model != event.old_text_model:
            chat_log.write(f"[green bold]●[/green bold] Action model switched to {event.text_model}\n\n")
            model_changed = True
        if event.old_vision_model and event.vision_model != event.old_vision_model:
            chat_log.write(f"[green bold]●[/green bold] Vision model switched to {event.vision_model}\n\n")
            model_changed = True
        if model_changed:
            await self.docpixie_manager.switch_models()
        else:
            chat_log.write("[dim]No model changes made[/dim]\n\n")
        self.query_one("#status-label", Label).update(self.state_manager.get_status_text())


class DocumentEventMixin:
    """A mixin for handling document management events."""

    async def on_document_removed(self: 'DocPixieTUI', event: DocumentRemoved) -> None:
        """Handles a document removal event."""
        chat_log = self.query_one("#chat-log", ChatArea)
        removed_count = sum(1 for doc_id in event.document_ids if self.state_manager.remove_document(doc_id))
        for doc_id in event.document_ids:
            try:
                if self.docpixie and not self.docpixie_manager.delete_document_sync(doc_id):
                    chat_log.write(f"[warning]Warning: Could not delete Document {doc_id} from storage[/warning]\n")
            except Exception as e:
                chat_log.write(f"[error]Error deleting Document {doc_id}: {e}[/error]\n")
        chat_log.write(f"[green bold]●[/green bold] Removed {removed_count} document(s) from index\n\n")
        self.query_one("#status-label", Label).update(self.state_manager.get_status_text())

    async def on_documents_indexed(self: 'DocPixieTUI', event: DocumentsIndexed) -> None:
        """Handles a documents indexed event."""
        chat_log = self.query_one("#chat-log", ChatArea)
        indexed_count = sum(1 for doc in event.documents if not any(d.id == doc.id for d in self.state_manager.indexed_documents))
        for doc in event.documents:
            self.state_manager.add_document(doc)
        chat_log.write(f"[green bold]●[/green bold] Successfully indexed {indexed_count} document(s)\n\n")
        self.query_one("#status-label", Label).update(self.state_manager.get_status_text())
