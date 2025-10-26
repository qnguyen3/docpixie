"""
Task display management for the DocPixie CLI.

This module provides the `TaskDisplayManager` class, which is responsible for
rendering updates about the RAG agent's task plan and progress in the chat
interface.
"""

from typing import TYPE_CHECKING, Any
from .state_manager import AppStateManager
from .widgets import ChatArea

if TYPE_CHECKING:
    from .app import DocPixieTUI


class TaskDisplayManager:
    """
    Manages the display of the agent's task plan and progress.

    This class receives task-related events from the `DocPixieManager` and
    translates them into visual updates in the `ChatArea` widget.

    Attributes:
        app: The main `DocPixieTUI` application instance.
        state_manager: The application's state manager.
    """

    def __init__(self, app: 'DocPixieTUI', state_manager: AppStateManager):
        """
        Initializes the `TaskDisplayManager`.

        Args:
            app: The main `DocPixieTUI` application instance.
            state_manager: The application's state manager.
        """
        self.app = app
        self.state_manager = state_manager

    def display_task_update(self, event_type: str, data: Any) -> None:
        """
        Displays updates related to the agent's task plan and execution.

        Args:
            event_type: The type of the task-related event (e.g.,
                'plan_created', 'task_started').
            data: The data associated with the event.
        """
        chat_log = self.app.query_one("#chat-log", ChatArea)
        event_handlers = {
            'plan_created': self._handle_plan_created,
            'plan_updated': self._handle_plan_updated,
            'task_started': self._handle_task_started,
            'pages_selected': self._handle_pages_selected,
            'task_completed': self._handle_task_completed,
        }
        if handler := event_handlers.get(event_type):
            handler(chat_log, data)

    def _handle_plan_created(self, chat_log: ChatArea, data: Any):
        """Handles the 'plan_created' event."""
        self.state_manager.current_plan = data
        self.state_manager.completed_tasks.clear()
        chat_log.hide_processing_status(mark_done=True, final_text="Planning")
        chat_log.show_plan(data)

    def _handle_plan_updated(self, chat_log: ChatArea, data: Any):
        """Handles the 'plan_updated' event."""
        self.state_manager.current_plan = data
        chat_log.show_plan(data, is_update=True, completed_tasks=list(self.state_manager.completed_tasks))

    def _handle_task_started(self, chat_log: ChatArea, data: Any):
        """Handles the 'task_started' event."""
        task = data['task']
        task_name = getattr(task, 'name', str(task))
        doc_name = self._get_document_name_for_task(task)
        chat_log.show_task_progress(task_name, None, doc_name)

    def _handle_pages_selected(self, chat_log: ChatArea, data: Any):
        """Handles the 'pages_selected' event."""
        task = data['task']
        page_numbers = data.get('page_numbers', [])
        task_name = getattr(task, 'name', str(task))
        doc_name = self._get_document_name_for_task(task)
        chat_log.show_task_progress(task_name, len(page_numbers), doc_name)

    def _handle_task_completed(self, chat_log: ChatArea, data: Any):
        """Handles the 'task_completed' event."""
        task = data['task']
        task_name = getattr(task, 'name', str(task))
        chat_log.update_task_status(task_name, done=True)
        self.state_manager.completed_tasks.add(task_name)
        if self.state_manager.current_plan:
            chat_log.show_plan(
                self.state_manager.current_plan, is_update=True,
                completed_tasks=list(self.state_manager.completed_tasks)
            )

    def _get_document_name_for_task(self, task: Any) -> str:
        """
        Extracts the document name for a given task.

        Args:
            task: The task object.

        Returns:
            The name of the document associated with the task, or a default
            string if not found.
        """
        try:
            if task_doc_id := getattr(task, 'document', ''):
                if doc := next((d for d in self.state_manager.indexed_documents if d.id == task_doc_id), None):
                    return getattr(doc, 'name', 'document')
        except Exception:
            pass
        return 'document'