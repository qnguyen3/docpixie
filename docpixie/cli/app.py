#!/usr/bin/env python3
"""
The main application file for the DocPixie Textual CLI.

This module defines the main user interface for the DocPixie command-line
application, built using the Textual framework. It includes the main app class,
a setup screen for initial configuration, and custom widgets for the chat
interface.
"""

import asyncio
from typing import Optional, Any

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal
from textual.widgets import Header, Footer, Input, Static, Label, TextArea
from textual.screen import Screen
import pyfiglet

from docpixie import DocPixie

from .config import get_config_manager
from .state_manager import AppStateManager
from .commands import CommandHandler
from .docpixie_manager import DocPixieManager
from .task_display import TaskDisplayManager
from .event_handlers import (
    CommandEventMixin, ConversationEventMixin,
    ModelEventMixin, DocumentEventMixin
)
from .styles import SETUP_SCREEN_CSS, MAIN_APP_CSS
from .widgets import (
    CommandPalette, ChatArea
)


class ChatInput(TextArea):
    """
    A custom `TextArea` for chat input that submits on Enter.
    """

    BINDINGS = [
        Binding("ctrl+d", "show_documents", "Documents", priority=True),
        Binding("ctrl+/", "toggle_palette", "Commands", priority=True),
        Binding("shift+enter", "add_newline", "New line", priority=True),
        Binding("ctrl+j", "add_newline", "New line", priority=True),
        Binding("meta+enter", "add_newline", "New line", priority=True),
        Binding("enter", "submit_message", "Submit", priority=True),
    ]

    def action_submit_message(self) -> None:
        """Submits the chat message when the Enter key is pressed."""
        if hasattr(self.app, 'submit_chat_message'):
            asyncio.create_task(self.app.submit_chat_message())

    def action_add_newline(self) -> None:
        """Inserts a newline character on Shift+Enter."""
        self.insert("\n")

    def action_show_documents(self) -> None:
        """Forwards the 'show_documents' action to the main app."""
        if hasattr(self.app, 'action_show_documents'):
            self.app.action_show_documents()

    def action_toggle_palette(self) -> None:
        """Forwards the 'toggle_palette' action to the main app."""
        if hasattr(self.app, 'action_toggle_palette'):
            self.app.action_toggle_palette()


class SetupScreen(Screen):
    """
    A screen for first-time setup, specifically for API key configuration.
    """

    CSS = SETUP_SCREEN_CSS
    BINDINGS = [
        Binding("escape", "quit_if_empty", "Quit"),
    ]

    def compose(self) -> ComposeResult:
        """Composes the UI for the setup screen."""
        with Container(id="setup-container"):
            yield Static("[bold]Welcome to DocPixie![/bold]", classes="title")
            yield Static("DocPixie needs an OpenRouter API key to work with documents.", classes="setup-text")
            yield Static("Get your API key from: https://openrouter.ai/keys", classes="setup-text")
            yield Input(placeholder="Enter your OpenRouter API key...", id="api-input", password=True)
            yield Static("Press Enter to confirm • Press Esc to quit (only if key empty)", id="setup-hint")

    async def on_mount(self) -> None:
        """Called when the screen is mounted."""
        self.query_one("#api-input", Input).focus()

    def action_confirm(self) -> None:
        """Confirms and saves the entered API key."""
        api_input = self.query_one("#api-input", Input)
        api_key = api_input.value.strip()

        if not api_key:
            api_input.placeholder = "API key cannot be empty!"
            return

        get_config_manager().set_api_key(api_key)
        self.app.pop_screen()
        asyncio.create_task(self.app.docpixie_manager.initialize_docpixie())

    def action_quit_if_empty(self) -> None:
        """Quits the application if the API key input is empty."""
        api_input = self.query_one("#api-input", Input)
        if not api_input.value.strip():
            self.app.exit()
        else:
            self.query_one("#setup-hint", Static).update("Clear the key to quit with Esc, or press Enter to save.")

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        """Handles the submission of the input field."""
        self.action_confirm()


class DocPixieTUI(
    App,
    CommandEventMixin,
    ConversationEventMixin,
    ModelEventMixin,
    DocumentEventMixin
):
    """
    The main DocPixie Terminal UI application class.

    This class orchestrates the entire CLI, managing state, handling user
    input, and displaying the chat interface.

    Attributes:
        docpixie: An optional instance of the `DocPixie` main class.
        state_manager: Manages the application's state.
        config_manager: Manages configuration settings.
        command_handler: Handles user commands.
        docpixie_manager: Manages the `DocPixie` instance and its operations.
        task_display_manager: Manages the display of agent task updates.
    """

    CSS = MAIN_APP_CSS
    BINDINGS = [
        ("ctrl+n", "new_conversation", "New Conversation"),
        ("ctrl+l", "show_conversations", "Conversations"),
        ("ctrl+o", "show_models", "Model Config"),
        ("ctrl+d", "show_documents", "Documents"),
        ("ctrl+slash", "toggle_palette", "Commands"),
        ("ctrl+q", "quit", "Quit"),
    ]

    def __init__(self):
        """Initializes the DocPixieTUI application."""
        super().__init__()
        self.docpixie: Optional[DocPixie] = None
        self.state_manager = AppStateManager()
        self.config_manager = get_config_manager()
        self.command_handler = CommandHandler(self, self.state_manager)
        self.docpixie_manager = DocPixieManager(self, self.state_manager)
        self.task_display_manager = TaskDisplayManager(self, self.state_manager)

    def compose(self) -> ComposeResult:
        """Composes the main UI layout of the application."""
        yield Header(show_clock=True)
        with Container(id="chat-container"):
            yield ChatArea(id="chat-log")
            with Horizontal(id="status-bar"):
                yield Label(self.state_manager.get_status_text(), id="status-label")
            with Horizontal(id="input-container"):
                yield Static(">", id="prompt-indicator")
                yield ChatInput("", id="chat-input", language=None, tab_behavior="indent", show_line_numbers=False)
            yield Label(self.state_manager.default_input_hint, id="input-hint")
        yield CommandPalette(id="command-palette")
        yield Footer()

    async def on_mount(self) -> None:
        """Called when the application is mounted."""
        self.set_timer(0.1, self.deferred_init)
        self.call_after_refresh(lambda: self.query_one("#chat-input", ChatInput).focus())

    async def deferred_init(self) -> None:
        """Performs deferred initialization after the UI has been rendered."""
        if not self.config_manager.has_api_key():
            await self.push_screen(SetupScreen())
        else:
            await self.docpixie_manager.initialize_docpixie()

    def show_welcome_message(self) -> None:
        """Displays the welcome message and instructions."""
        from rich.panel import Panel
        from rich.align import Align
        from rich.text import Text

        figlet_text = pyfiglet.figlet_format("DocPixie CLI", font="big")
        colors = ["#ff4da6", "#ff66b3", "#ff80bf", "#ff99cc", "#ffb3d9", "#ffcce6"]
        ascii_art = Text()
        for line in figlet_text.split("\n"):
            if line.strip():
                colored_line = Text()
                for i, char in enumerate(line):
                    if char.strip():
                        color_index = (i * (len(colors) - 1)) // max(len(line) - 1, 1)
                        colored_line.append(char, style=f"{colors[color_index]} bold")
                    else:
                        colored_line.append(char)
                ascii_art.append(colored_line).append("\n")

        welcome_content = Text("\n", justify="center").append(ascii_art).append("\n\n")
        if self.state_manager.indexed_documents:
            welcome_content.append(f"{len(self.state_manager.indexed_documents)} document(s) indexed and ready!\n\n", style="bold green")
        else:
            welcome_content.append("No documents indexed yet\n", style="yellow").append("Add PDFs to ./documents and type ", style="dim").append("/index", style="bold cyan").append(" to get started\n\n", style="dim")
        welcome_content.append("Start chatting with your documents or type ").append("/", style="bold cyan").append(" to see all commands")

        self.query_one("#chat-log", ChatArea).write(Panel(
            Align.center(welcome_content), title="[bold #ff99cc]DocPixie[/]", border_style="#ff99cc", padding=(1, 2)
        ))

    async def submit_chat_message(self) -> None:
        """Submits the chat message from the input `TextArea`."""
        if self.state_manager.command_palette_active:
            command_palette = self.query_one("#command-palette", CommandPalette)
            if selected_command := command_palette.select_current_command():
                command_palette.hide()
                self.state_manager.command_palette_active = False
                self.query_one("#chat-input", ChatInput).clear()
                await self.handle_command(selected_command)
            return

        text_area = self.query_one("#chat-input", ChatInput)
        if user_input := text_area.text.strip():
            text_area.clear()
            await self.submit_text(user_input)

    async def submit_text(self, user_input: str) -> None:
        """Handles the submission of text from the input `TextArea`."""
        if self.state_manager.processing or not user_input:
            return

        if self.state_manager.command_palette_active:
            self.query_one("#command-palette", CommandPalette).hide()
            self.state_manager.command_palette_active = False

        if user_input.startswith("/"):
            await self.handle_command(user_input.lower())
            return

        self.query_one("#chat-log", ChatArea).add_user_message(user_input)
        self.set_chat_input_enabled(False)
        try:
            await self.docpixie_manager.process_query(user_input, self._task_callback)
        finally:
            self.set_chat_input_enabled(True)

    async def _task_callback(self, event_type: str, data: Any):
        """A callback function to handle task updates from the agent."""
        self.call_from_thread(self.task_display_manager.display_task_update, event_type, data)

    def set_chat_input_enabled(self, enabled: bool) -> None:
        """Enables or disables the chat input and updates the hint text."""
        text_area = self.query_one("#chat-input", ChatInput)
        hint = self.query_one("#input-hint", Label)
        text_area.disabled = not enabled
        if enabled:
            hint.update(self.state_manager.default_input_hint)
            self.call_after_refresh(text_area.focus)
        else:
            hint.update("⏳ Agent is working… input disabled until response.")

    async def handle_command(self, command: str) -> None:
        """Handles the execution of slash commands."""
        await self.command_handler.handle_command(command)

    def action_quit(self) -> None:
        """Quits the application."""
        self.exit()

    def action_new_conversation(self) -> None:
        """Starts a new conversation."""
        asyncio.create_task(self.handle_command("/new"))

    def action_show_conversations(self) -> None:
        """Shows the conversation list."""
        asyncio.create_task(self.handle_command("/conversations"))

    def action_show_models(self) -> None:
        """Shows the model selector."""
        asyncio.create_task(self.handle_command("/model"))

    def action_show_documents(self) -> None:
        """Shows the document manager."""
        asyncio.create_task(self.handle_command("/documents"))

    def action_toggle_palette(self) -> None:
        """Toggles the visibility of the command palette."""
        if self.state_manager.processing:
            return
        command_palette = self.query_one("#command-palette", CommandPalette)
        text_area = self.query_one("#chat-input", ChatInput)
        self.state_manager.command_palette_active = not self.state_manager.command_palette_active
        if self.state_manager.command_palette_active:
            command_palette.show("/")
            text_area.text = "/"
            text_area.cursor_location = (0, 1)
        else:
            command_palette.hide()


def main():
    """The main entry point for the Textual CLI."""
    DocPixieTUI().run()


if __name__ == "__main__":
    main()
