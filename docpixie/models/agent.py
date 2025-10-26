"""
Agent models and data structures for DocPixie RAG Agent.

This module defines the data structures used by the RAG agent to manage tasks,
plans, and results.
"""

import uuid
from dataclasses import dataclass, field
from typing import List, Optional
from enum import Enum
from datetime import datetime

from .document import Page


class TaskStatus(str, Enum):
    """Enumeration for the status of an agent task."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


@dataclass
class ConversationMessage:
    """Represents a single message in a conversation.

    Attributes:
        role: The role of the message sender, either "user" or "assistant".
        content: The text content of the message.
        timestamp: The time the message was created.
        cost: The cost associated with generating this message, particularly for
            assistant messages which may involve multiple API calls.
    """
    role: str
    content: str
    timestamp: datetime = field(default_factory=datetime.now)
    cost: float = 0.0

    def __post_init__(self):
        """Validates the message data after initialization."""
        if self.role not in ["system", "user", "assistant"]:
            raise ValueError("Role must be 'system', 'user', or 'assistant'")
        if not self.content.strip():
            raise ValueError("Content cannot be empty")


@dataclass
class AgentTask:
    """Represents a single, discrete task for the agent to perform.

    Attributes:
        id: A unique identifier for the task.
        name: A short, descriptive name for the task.
        description: A more detailed description of what the task entails.
        status: The current status of the task.
        document: The ID of the document this task is associated with.
    """
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    description: str = ""
    status: TaskStatus = TaskStatus.PENDING
    document: str = ""

    def __post_init__(self):
        """Validates the task data after initialization."""
        if not self.name.strip():
            raise ValueError("Task name cannot be empty")
        if not self.description.strip():
            raise ValueError("Task description cannot be empty")


@dataclass
class TaskPlan:
    """Represents the agent's plan of action to address a user query.

    Attributes:
        initial_query: The user's query that this plan is designed to address.
        tasks: A list of `AgentTask` objects that make up the plan.
        current_iteration: The current iteration number in the agent's execution
            loop.
    """
    initial_query: str
    tasks: List[AgentTask] = field(default_factory=list)
    current_iteration: int = 0

    def get_next_pending_task(self) -> Optional[AgentTask]:
        """
        Retrieves the next task in the plan that has a 'pending' status.

        Returns:
            The next pending `AgentTask`, or `None` if no tasks are pending.
        """
        return next((task for task in self.tasks if task.status == TaskStatus.PENDING), None)

    def has_pending_tasks(self) -> bool:
        """
        Checks if there are any tasks in the plan with a 'pending' status.

        Returns:
            `True` if there are pending tasks, `False` otherwise.
        """
        return any(task.status == TaskStatus.PENDING for task in self.tasks)

    def mark_task_completed(self, task_id: str) -> bool:
        """
        Marks a specific task as completed.

        Args:
            task_id: The ID of the task to mark as completed.

        Returns:
            `True` if the task was found and marked, `False` otherwise.
        """
        task = next((t for t in self.tasks if t.id == task_id), None)
        if task:
            task.status = TaskStatus.COMPLETED
            return True
        return False

    def add_task(self, task: AgentTask):
        """
        Adds a new task to the plan.

        Args:
            task: The `AgentTask` to add to the plan.
        """
        self.tasks.append(task)

    def remove_task(self, task_id: str) -> bool:
        """
        Removes a task from the plan by its ID.

        Args:
            task_id: The ID of the task to remove.

        Returns:
            `True` if a task was removed, `False` otherwise.
        """
        original_length = len(self.tasks)
        self.tasks = [t for t in self.tasks if t.id != task_id]
        return len(self.tasks) < original_length

    def get_completed_tasks(self) -> List[AgentTask]:
        """
        Retrieves a list of all completed tasks in the plan.

        Returns:
            A list of `AgentTask` objects with a 'completed' status.
        """
        return [task for task in self.tasks if task.status == TaskStatus.COMPLETED]


@dataclass
class TaskResult:
    """Represents the result of executing a single agent task.

    Attributes:
        task: The `AgentTask` that was executed.
        selected_pages: A list of `Page` objects that were selected as relevant
            by the task.
        analysis: A textual summary or analysis produced by the task.
        pages_analyzed: The number of pages that were analyzed to produce this
            result.
    """
    task: AgentTask
    selected_pages: List[Page]
    analysis: str
    pages_analyzed: int = 0

    def __post_init__(self):
        """Calculates the number of pages analyzed after initialization."""
        self.pages_analyzed = len(self.selected_pages)


@dataclass
class AgentQueryResult:
    """
    Represents the final result of processing a user query through the agent.

    Attributes:
        query: The initial user query.
        answer: The final, synthesized answer to the query.
        selected_pages: A list of `Page` objects that were used to generate the
            answer.
        task_results: A list of `TaskResult` objects from the execution of the
            plan.
        total_iterations: The total number of iterations the agent performed.
        processing_time_seconds: The total time taken to process the query, in
            seconds.
        total_cost: The total monetary cost of all API calls made to process
            the query.
    """
    query: str
    answer: str
    selected_pages: List[Page]
    task_results: List[TaskResult] = field(default_factory=list)
    total_iterations: int = 0
    processing_time_seconds: float = 0.0
    total_cost: float = 0.0

    def get_unique_pages(self) -> List[Page]:
        """
        Retrieves a list of unique pages from all task results.

        This method filters out duplicate pages that may have been selected by
        multiple tasks.

        Returns:
            A list of unique `Page` objects.
        """
        seen_paths = set()
        unique_pages = []

        for page in self.selected_pages:
            if page.image_path not in seen_paths:
                seen_paths.add(page.image_path)
                unique_pages.append(page)

        return unique_pages

    def get_total_pages_analyzed(self) -> int:
        """
        Calculates the total number of pages analyzed across all tasks.

        Returns:
            The total count of pages analyzed.
        """
        return sum(result.pages_analyzed for result in self.task_results)
