"""
The DocPixie Adaptive RAG Agent.

This module contains the main orchestrator for the vision-based document
analysis pipeline. The `PixieRAGAgent` coordinates various sub-components to
process user queries, plan and execute tasks, and synthesize responses.
"""

import time
import logging
from typing import List, Optional, Dict, Any

from ..models.agent import (
    ConversationMessage, TaskPlan, TaskResult, AgentQueryResult, TaskStatus
)
from ..models.document import Document, Page
from ..providers.base import BaseProvider
from ..storage.base import BaseStorage
from ..core.config import DocPixieConfig
from ..exceptions import (
    ContextProcessingError, QueryReformulationError, QueryClassificationError,
    TaskPlanningError, PageSelectionError, TaskAnalysisError, ResponseSynthesisError
)
from .context_processor import ContextProcessor
from .query_reformulator import QueryReformulator
from .query_classifier import QueryClassifier
from .task_planner import TaskPlanner
from .page_selector import VisionPageSelector
from .synthesizer import ResponseSynthesizer
from .prompts import TASK_PROCESSING_PROMPT, SYSTEM_DOCPIXIE

logger = logging.getLogger(__name__)


class PixieRAGAgent:
    """
    An adaptive RAG agent with vision-based page selection and dynamic task planning.

    This agent is the core of the DocPixie system, orchestrating the entire
    query processing pipeline. It uses a vision-first approach to analyze
    documents, dynamically plans a series of tasks to answer a query, and can
    adapt its plan based on new findings.

    Key features:
    - Vision-first page selection: Analyzes actual page images.
    - Adaptive task planning: Can modify its plan based on findings.
    - Single-mode operation: No distinction between "Flash" and "Pro" modes.
    - Conversation-aware: Can process queries within a conversational context.

    Attributes:
        provider: The AI provider for making API calls.
        storage: The storage backend for accessing documents.
        config: The DocPixie configuration object.
        context_processor: Component for processing conversation history.
        query_reformulator: Component for reformulating queries.
        query_classifier: Component for classifying queries.
        task_planner: Component for creating and updating task plans.
        page_selector: Component for selecting relevant pages.
        synthesizer: Component for synthesizing the final response.
    """

    def __init__(
        self,
        provider: BaseProvider,
        storage: BaseStorage,
        config: DocPixieConfig
    ):
        """
        Initializes the PixieRAGAgent.

        Args:
            provider: An instance of a `BaseProvider` subclass.
            storage: An instance of a `BaseStorage` subclass.
            config: The DocPixie configuration object.
        """
        self.provider = provider
        self.storage = storage
        self.config = config

        self.context_processor = ContextProcessor(provider, config)
        self.query_reformulator = QueryReformulator(provider)
        self.query_classifier = QueryClassifier(provider)
        self.task_planner = TaskPlanner(provider)
        self.page_selector = VisionPageSelector(provider, config)
        self.synthesizer = ResponseSynthesizer(provider)

        logger.info("Initialized DocPixie RAG Agent")

    def _accumulate_cost(self, total_cost: float) -> float:
        """Accumulates the cost from the last API call, if available."""
        if hasattr(self.provider, 'get_last_cost'):
            last_cost = self.provider.get_last_cost()
            if last_cost is not None:
                return total_cost + last_cost
        return total_cost

    async def process_query(
        self,
        query: str,
        conversation_history: Optional[List[ConversationMessage]] = None,
        task_update_callback: Optional[Any] = None
    ) -> AgentQueryResult:
        """
        Processes a user query through the adaptive RAG pipeline.

        Args:
            query: The user's question.
            conversation_history: The history of the current conversation.
            task_update_callback: An optional callback function to receive
                updates on the agent's progress.

        Returns:
            An `AgentQueryResult` containing the response and metadata.
        """
        start_time = time.time()
        total_cost = 0.0

        try:
            logger.info(f"Processing query: {query[:100]}...")

            processed_context = ""
            if conversation_history:
                processed_context, _ = await self.context_processor.process_conversation_context(
                    conversation_history, query
                )
                total_cost = self._accumulate_cost(total_cost)
                logger.info("Processed conversation context")

            reformulated_query = await self.query_reformulator.reformulate_with_context(
                query, processed_context
            ) if conversation_history else query
            if query != reformulated_query:
                logger.info(f"Reformulated query: '{query}' → '{reformulated_query}'")

            classification = await self.query_classifier.classify_query(reformulated_query)
            total_cost = self._accumulate_cost(total_cost)
            logger.info(f"Query classification: {classification['reasoning']}")

            if not classification["needs_documents"]:
                return self._create_direct_answer_result(query, classification["reasoning"], total_cost)

            documents = await self.storage.get_all_documents()
            if not documents:
                logger.warning("No documents available for analysis")
                return self._create_no_documents_result(query)

            logger.info(f"Found {len(documents)} documents")

            task_plan = await self.task_planner.create_initial_plan(reformulated_query, documents)
            if task_update_callback:
                await task_update_callback('plan_created', task_plan)

            task_results = await self._execute_adaptive_plan(
                task_plan, reformulated_query, documents, conversation_history, task_update_callback
            )
            total_cost = self._accumulate_cost(total_cost)

            final_answer = await self.synthesizer.synthesize_response(reformulated_query, task_results)
            processing_time = time.time() - start_time
            all_selected_pages = [page for result in task_results for page in result.selected_pages]

            result = AgentQueryResult(
                query=query,
                answer=final_answer,
                selected_pages=all_selected_pages,
                task_results=task_results,
                total_iterations=task_plan.current_iteration,
                processing_time_seconds=processing_time,
                total_cost=total_cost
            )
            logger.info(f"Query processed successfully in {processing_time:.2f}s")
            return result

        except Exception as e:
            logger.error(f"Failed to process query: {e}")
            return self._create_error_result(query, str(e), time.time() - start_time)

    async def _execute_adaptive_plan(
        self,
        task_plan: TaskPlan,
        original_query: str,
        documents: List[Document],
        conversation_history: Optional[List[ConversationMessage]] = None,
        task_update_callback: Optional[Any] = None
    ) -> List[TaskResult]:
        """Executes a task plan with adaptive replanning."""
        task_results = []
        iteration = 0
        while (task_plan.has_pending_tasks() and iteration < self.config.max_agent_iterations):
            iteration += 1
            logger.info(f"Agent iteration {iteration}")

            current_task = task_plan.get_next_pending_task()
            if not current_task:
                break

            logger.info(f"Executing task: {current_task.name}")
            current_task.status = TaskStatus.IN_PROGRESS
            if task_update_callback:
                await task_update_callback('task_started', {'task': current_task, 'plan': task_plan})

            task_result = await self._execute_single_task(
                current_task, documents, original_query, conversation_history, task_update_callback
            )

            current_task.status = TaskStatus.COMPLETED
            task_results.append(task_result)
            logger.info(f"Task completed: {current_task.name} (analyzed {task_result.pages_analyzed} pages)")
            if task_update_callback:
                await task_update_callback('task_completed', {'task': current_task, 'result': task_result, 'plan': task_plan})

            if task_plan.has_pending_tasks():
                logger.info("Checking if task plan needs updating...")
                old_task_count = len(task_plan.tasks)
                task_plan = await self.task_planner.update_plan(
                    task_plan, task_result, original_query, documents
                )
                if task_update_callback and len(task_plan.tasks) != old_task_count:
                    await task_update_callback('plan_updated', task_plan)

        task_plan.current_iteration = iteration
        logger.info(f"Task execution completed after {iteration} iterations")
        return task_results

    async def _execute_single_task(
        self,
        task: Any,  # AgentTask
        documents: List[Document],
        original_query: str,
        conversation_history: Optional[List[ConversationMessage]] = None,
        task_update_callback: Optional[Any] = None
    ) -> TaskResult:
        """Executes a single task, including page selection and analysis."""
        try:
            task_doc = next((doc for doc in documents if doc.id == task.document), None)
            if task_doc:
                task_pages = task_doc.pages
                logger.info(f"Task {task.name} assigned to document: {task_doc.name} ({len(task_pages)} pages)")
            else:
                task_pages = [page for doc in documents for page in doc.pages]
                logger.warning(f"Task {task.name} has no document assignment, using all pages")

            selected_pages = await self.page_selector.select_pages_for_task(
                query=task.name, query_description=task.description, task_pages=task_pages
            )
            logger.info(f"Selected {len(selected_pages)} pages for task: {task.name}")
            if task_update_callback:
                page_numbers = [p.page_number for p in selected_pages]
                await task_update_callback('pages_selected', {'task': task, 'page_numbers': page_numbers})

            analysis = await self._analyze_pages_for_task(
                task, selected_pages, original_query, conversation_history
            )
            return TaskResult(task=task, selected_pages=selected_pages, analysis=analysis)
        except Exception as e:
            logger.error(f"Failed to execute task {task.name}: {e}")
            return TaskResult(task=task, selected_pages=[], analysis=f"Task execution failed: {e}")

    async def _analyze_pages_for_task(
        self,
        task: Any,  # AgentTask
        pages: List[Page],
        original_query: str,
        conversation_history: Optional[List[ConversationMessage]] = None
    ) -> str:
        """Analyzes a set of pages to complete a specific task."""
        if not pages:
            return f"No relevant pages found for task: {task.name}"
        try:
            memory_summary = self._build_memory_summary(conversation_history)
            prompt = TASK_PROCESSING_PROMPT.format(
                task_description=task.description,
                search_queries=task.description,
                memory_summary=memory_summary
            )
            user_content = [{"type": "text", "text": prompt}]
            for i, page in enumerate(pages, 1):
                user_content.extend([
                    {"type": "image_path", "image_path": page.image_path, "detail": "high"},
                    {"type": "text", "text": f"[Page {i} from document]"}
                ])
            messages = [
                {"role": "system", "content": SYSTEM_DOCPIXIE},
                {"role": "user", "content": user_content}
            ]
            result = await self.provider.process_multimodal_messages(
                messages=messages, max_tokens=600, temperature=0.3
            )
            return result.strip()
        except Exception as e:
            logger.error(f"Failed to analyze pages for task {task.name}: {e}")
            return f"Page analysis failed for task {task.name}: {e}"

    def _build_memory_summary(self, conversation_history: Optional[List[ConversationMessage]]) -> str:
        """Builds a summary of the recent conversation history."""
        if not conversation_history:
            return "CONVERSATION CONTEXT: This is the first query in the conversation."
        recent_messages = conversation_history[-4:]
        context_parts = ["CONVERSATION CONTEXT:"]
        for msg in recent_messages:
            role = "User" if msg.role == "user" else "Assistant"
            content = (msg.content[:100] + "...") if len(msg.content) > 100 else msg.content
            context_parts.append(f"- {role}: {content}")
        return "\n".join(context_parts)

    def _create_no_documents_result(self, query: str) -> AgentQueryResult:
        """Creates a result for when no documents are available."""
        return AgentQueryResult(
            query=query,
            answer="I don't have any documents to analyze. Please upload some documents first.",
            selected_pages=[], task_results=[], total_cost=0.0
        )

    def _create_error_result(self, query: str, error_message: str, processing_time: float) -> AgentQueryResult:
        """Creates a result for when an error occurs."""
        return AgentQueryResult(
            query=query,
            answer=f"I encountered an error while processing your query: {error_message}",
            selected_pages=[], task_results=[],
            processing_time_seconds=processing_time, total_cost=0.0
        )

    def _create_direct_answer_result(self, query: str, reasoning: str, total_cost: float = 0.0) -> AgentQueryResult:
        """Creates a result for queries that don't require document analysis."""
        return AgentQueryResult(
            query=query,
            answer=f"This query doesn't require document analysis. {reasoning}",
            selected_pages=[], task_results=[], total_cost=total_cost
        )

    async def process_conversation_query(
        self,
        query: str,
        conversation_history: List[ConversationMessage]
    ) -> AgentQueryResult:
        """
        A convenience method to process a query within a conversation.
        """
        return await self.process_query(query, conversation_history)

    def get_agent_stats(self) -> Dict[str, Any]:
        """Returns statistics and configuration information about the agent."""
        return {
            "provider": self.provider.__class__.__name__,
            "storage": self.storage.__class__.__name__,
            "max_iterations": self.config.max_agent_iterations,
            "max_pages_per_task": self.config.max_pages_per_task,
            "max_tasks_per_plan": self.config.max_tasks_per_plan,
        }
