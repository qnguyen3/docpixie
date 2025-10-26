"""
State management for the DocPixie CLI application.

This module provides the `AppStateManager` class, which centralizes the
management of the application's state, including conversations, documents,
and UI-related states.
"""

from pathlib import Path
from typing import List, Optional, Any, Set
from docpixie import ConversationMessage
from docpixie.models.document import Document
from .config import get_config_manager
from .conversation_storage import ConversationStorage


class AppStateManager:
    """
    Manages the application state, including conversations, documents, and UI state.

    This class serves as a single source of truth for the application's state,
    making it easier to manage and reason about the data and UI.

    Attributes:
        indexed_documents: A list of currently indexed documents.
        conversation_history: A list of messages in the current conversation.
        current_conversation_id: The ID of the active conversation.
        documents_folder: The path to the folder where documents are stored.
        processing: A boolean indicating if the app is currently processing a query.
        command_palette_active: A boolean for the command palette's visibility.
        partial_command: The partial command string for command palette filtering.
        default_input_hint: The default hint text for the input area.
        current_plan: The current task plan from the RAG agent.
        completed_tasks: A set of completed task names.
        config_manager: An instance of the `ConfigManager`.
        conversation_storage: An instance of the `ConversationStorage`.
    """

    def __init__(self):
        """Initializes the `AppStateManager`."""
        self.indexed_documents: List[Document] = []
        self.conversation_history: List[ConversationMessage] = []
        self.current_conversation_id: Optional[str] = None
        self.documents_folder = Path("./documents")
        self.processing = False
        self.command_palette_active = False
        self.partial_command = ""
        self.default_input_hint = "Press / for commands • Shift+Enter: new line • Shift+Tab: switch panel"
        self.current_plan: Optional[Any] = None
        self.completed_tasks: Set[str] = set()
        self.config_manager = get_config_manager()
        self.conversation_storage = ConversationStorage()

    def get_status_text(self) -> str:
        """Generates the text for the status bar."""
        text_model, vision_model = self.config_manager.get_models()
        segments = [
            f"📄: {len(self.indexed_documents)}",
            f"🧠: {text_model.split('/')[-1]}",
            f"👁️: {vision_model.split('/')[-1]}",
        ]
        if self.current_conversation_id:
            conv = next((c for c in self.conversation_storage.list_local_conversations() if c.id == self.current_conversation_id), None)
            if conv:
                conv_name = (conv.name[:20] + "...") if len(conv.name) > 20 else conv.name
                segments.append(f"💬: {conv_name}")
                cost = getattr(conv, "total_cost", 0.0) or 0.0
                segments.append(f"💰: {cost:.6f}" if cost < 0.01 else f"💰: {cost:.4f}")
        return " | ".join(segments)

    def add_document(self, document: Document) -> None:
        """Adds a document to the list of indexed documents."""
        if not any(d.id == document.id for d in self.indexed_documents):
            self.indexed_documents.append(document)

    def remove_document(self, document_id: str) -> bool:
        """Removes a document from the list of indexed documents."""
        initial_len = len(self.indexed_documents)
        self.indexed_documents = [d for d in self.indexed_documents if d.id != document_id]
        return len(self.indexed_documents) < initial_len

    def clear_documents(self) -> None:
        """Clears all indexed documents."""
        self.indexed_documents.clear()

    def add_conversation_message(self, message: ConversationMessage) -> None:
        """Adds a message to the current conversation history."""
        self.conversation_history.append(message)

    def limit_conversation_history(self, max_messages: int = 20) -> None:
        """Limits the conversation history to a maximum number of messages."""
        if len(self.conversation_history) > max_messages:
            self.conversation_history = self.conversation_history[-max_messages:]

    def clear_conversation_history(self) -> None:
        """Clears the current conversation history."""
        self.conversation_history.clear()

    def set_current_conversation(self, conversation_id: Optional[str]) -> None:
        """Sets the ID of the current conversation."""
        self.current_conversation_id = conversation_id

    def create_new_conversation(self) -> str:
        """Creates a new conversation and returns its ID."""
        doc_ids = [doc.id for doc in self.indexed_documents]
        self.current_conversation_id = self.conversation_storage.create_new_conversation(doc_ids)
        self.conversation_history = []
        return self.current_conversation_id

    def load_conversation(self, conversation_id: str) -> bool:
        """Loads a conversation by its ID."""
        if result := self.conversation_storage.load_conversation(conversation_id):
            _, self.conversation_history = result
            self.current_conversation_id = conversation_id
            return True
        return False

    def save_current_conversation(self) -> None:
        """Saves the current conversation to storage."""
        if self.current_conversation_id and self.conversation_history:
            self.conversation_storage.save_conversation(
                self.current_conversation_id, self.conversation_history, [d.id for d in self.indexed_documents]
            )

    def get_last_conversation_id(self) -> Optional[str]:
        """Gets the ID of the last active conversation."""
        return self.conversation_storage.get_last_conversation()

    def set_processing(self, processing: bool) -> None:
        """Sets the application's processing state."""
        self.processing = processing

    def is_processing(self) -> bool:
        """Checks if the application is currently processing."""
        return self.processing

    def set_command_palette_active(self, active: bool) -> None:
        """Sets the active state of the command palette."""
        self.command_palette_active = active

    def is_command_palette_active(self) -> bool:
        """Checks if the command palette is active."""
        return self.command_palette_active

    def set_partial_command(self, command: str) -> None:
        """Sets the partial command text for filtering."""
        self.partial_command = command

    def get_partial_command(self) -> str:
        """Gets the partial command text."""
        return self.partial_command

    def set_current_plan(self, plan: Optional[Any]) -> None:
        """Sets the current task plan from the agent."""
        self.current_plan = plan

    def get_current_plan(self) -> Optional[Any]:
        """Gets the current task plan."""
        return self.current_plan

    def clear_task_plan(self) -> None:
        """Clears the current task plan and completed tasks."""
        self.current_plan = None
        self.completed_tasks.clear()

    def add_completed_task(self, task_name: str) -> None:
        """Adds a task name to the set of completed tasks."""
        self.completed_tasks.add(task_name)

    def get_completed_tasks(self) -> List[str]:
        """Gets a list of completed task names."""
        return list(self.completed_tasks)

    def has_documents(self) -> bool:
        """Checks if there are any indexed documents."""
        return bool(self.indexed_documents)

    def has_conversation_history(self) -> bool:
        """Checks if there is any conversation history."""
        return bool(self.conversation_history)
