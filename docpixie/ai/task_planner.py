"""
Adaptive task planner for the DocPixie RAG Agent.

This module provides the `TaskPlanner` class, which is responsible for creating
an initial plan of action to answer a user's query and for dynamically
updating that plan based on the findings of the agent.
"""

import json
import uuid
import logging
from typing import List, Optional

from ..models.agent import AgentTask, TaskPlan, TaskResult, TaskStatus
from ..models.document import Document
from ..providers.base import BaseProvider
from ..exceptions import TaskPlanningError
from ..core.utils import sanitize_llm_json
from .prompts import (
    ADAPTIVE_INITIAL_PLANNING_PROMPT,
    ADAPTIVE_PLAN_UPDATE_PROMPT,
    SYSTEM_ADAPTIVE_PLANNER
)

logger = logging.getLogger(__name__)


class TaskPlanner:
    """
    An adaptive task planner that creates and modifies task plans for the agent.

    This class is a key component of the agent's adaptive behavior. It can
    create an initial set of tasks to address a user's query and, more
    importantly, it can revise the plan by adding, removing, or modifying tasks
    based on the information gathered during the execution of previous tasks.

    Attributes:
        provider: The AI provider for making API calls.
    """

    def __init__(self, provider: BaseProvider):
        """
        Initializes the TaskPlanner.

        Args:
            provider: An instance of a `BaseProvider` subclass.
        """
        self.provider = provider

    async def create_initial_plan(
        self,
        query: str,
        documents: Optional[List[Document]] = None
    ) -> TaskPlan:
        """
        Creates an initial task plan based on the user's query and available documents.

        Args:
            query: The user's question or request.
            documents: A list of available documents for analysis.

        Returns:
            A `TaskPlan` object containing an initial set of tasks.

        Raises:
            TaskPlanningError: If the task planning process fails.
        """
        try:
            logger.info(f"Creating initial task plan for query: {query[:50]}...")
            documents_text = self._format_documents_for_prompt(documents)
            prompt = ADAPTIVE_INITIAL_PLANNING_PROMPT.format(query=query, documents=documents_text)
            messages = [
                {"role": "system", "content": SYSTEM_ADAPTIVE_PLANNER},
                {"role": "user", "content": prompt}
            ]
            result = await self.provider.process_text_messages(
                messages=messages, max_tokens=8192, temperature=0.3
            )
            task_plan = self._parse_initial_plan(result, query, documents)
            logger.info(f"Created initial plan with {len(task_plan.tasks)} tasks")
            for task in task_plan.tasks:
                logger.debug(f"Task: {task.name} - Document: {task.document}")
            return task_plan
        except Exception as e:
            logger.error(f"Failed to create initial plan: {e}")
            raise TaskPlanningError(f"Failed to create initial task plan: {e}")

    async def update_plan(
        self,
        current_plan: TaskPlan,
        latest_result: TaskResult,
        original_query: str,
        documents: Optional[List[Document]] = None
    ) -> TaskPlan:
        """
        Adaptively updates the task plan based on the latest findings.

        Args:
            current_plan: The current `TaskPlan`.
            latest_result: The result from the most recently completed task.
            original_query: The original user query for context.
            documents: The list of available documents.

        Returns:
            An updated `TaskPlan` object.
        """
        result = None
        try:
            logger.info(f"Updating task plan after completing: {latest_result.task.name}")
            plan_status = self._build_plan_status(current_plan)
            progress_summary = self._build_progress_summary(current_plan, latest_result)
            available_documents = self._format_documents_for_prompt(documents)
            prompt = ADAPTIVE_PLAN_UPDATE_PROMPT.format(
                original_query=original_query,
                available_documents=available_documents,
                current_plan_status=plan_status,
                completed_task_name=latest_result.task.name,
                task_findings=latest_result.analysis,
                progress_summary=progress_summary
            )
            messages = [
                {"role": "system", "content": SYSTEM_ADAPTIVE_PLANNER},
                {"role": "user", "content": prompt}
            ]
            result = await self.provider.process_text_messages(
                messages=messages, max_tokens=8192, temperature=0.3
            )
            updated_plan = self._apply_plan_updates(current_plan, result)
            logger.info(f"Plan updated - now has {len(updated_plan.tasks)} tasks")
            return updated_plan
        except Exception as e:
            logger.error(f"Failed to update plan: {e}")
            raise TaskPlanningError(f"Failed to update task plan: {e}. \nRaw response: \n{result}")

    def _parse_initial_plan(self, result: str, query: str, documents: Optional[List[Document]] = None) -> TaskPlan:
        """Parses the initial planning response and creates a TaskPlan."""
        try:
            plan_data = json.loads(sanitize_llm_json(result))
            valid_doc_ids = {doc.id for doc in documents} if documents else set()
            tasks = [
                AgentTask(
                    id=str(uuid.uuid4()),
                    name=task_data.get("name", "Unnamed Task"),
                    description=task_data.get("description", ""),
                    document=task_data.get("document", "") if task_data.get("document", "") in valid_doc_ids else "",
                    status=TaskStatus.PENDING
                )
                for task_data in plan_data.get("tasks", [])
            ]
            if len(tasks) > 4:
                tasks = tasks[:4]
                logger.debug("Limited initial tasks to 4")
            return TaskPlan(initial_query=query, tasks=tasks)
        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f"Failed to parse initial plan: {e}")
            raise TaskPlanningError(f"Failed to parse task plan JSON: {e}, Raw response: {result}")

    def _apply_plan_updates(self, current_plan: TaskPlan, update_result: str) -> TaskPlan:
        """Applies updates to the current plan based on the agent's decision."""
        try:
            update_data = json.loads(sanitize_llm_json(update_result))
            action = update_data.get("action", "continue")
            reason = update_data.get("reason", "No reason provided")
            logger.debug(f"Plan update action: {action} - {reason}")

            if action == "add_tasks":
                for task_data in update_data.get("new_tasks", []):
                    current_plan.add_task(AgentTask(
                        name=task_data.get("name", "New Task"),
                        description=task_data.get("description", ""),
                        document=task_data.get("document", ""),
                        status=TaskStatus.PENDING
                    ))
                    logger.info(f"Added new task: {task_data.get('name')} - Document: {task_data.get('document')}")
            elif action == "remove_tasks":
                for task_id in update_data.get("tasks_to_remove", []):
                    if current_plan.remove_task(task_id):
                        logger.info(f"Removed task: {task_id}")
            elif action == "modify_tasks":
                for modification in update_data.get("modified_tasks", []):
                    task = next((t for t in current_plan.tasks if t.id == modification.get("task_id")), None)
                    if task and task.status == TaskStatus.PENDING:
                        task.name = modification.get("new_name", task.name)
                        task.description = modification.get("new_description", task.description)
                        task.document = modification.get("new_document", task.document)
                        logger.info(f"Modified task '{task.name}'")

            current_plan.current_iteration += 1
            return current_plan
        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f"Failed to parse plan updates: {e}")
            raise TaskPlanningError(f"Failed to parse plan update JSON: {e}")

    def _format_documents_for_prompt(self, documents: Optional[List[Document]]) -> str:
        """Formats a list of documents into a string for the prompt."""
        if not documents:
            return "No documents available"
        return "\n\n".join([
            f"{doc.id}: {doc.name}\nSummary: {doc.summary or f'Document with {len(doc.pages)} pages'}"
            for doc in documents
        ])

    def _build_plan_status(self, plan: TaskPlan) -> str:
        """Builds a text summary of the current plan status."""
        return "\n".join([f"- {task.name}: {task.status.value}" for task in plan.tasks])

    def _build_progress_summary(self, plan: TaskPlan, latest_result: TaskResult) -> str:
        """Builds a summary of the progress so far."""
        completed_tasks = plan.get_completed_tasks()
        if not completed_tasks:
            return f"Just completed first task: {latest_result.task.name}"
        return "Completed tasks:\n" + "\n".join([f"✓ {task.name}" for task in completed_tasks])
