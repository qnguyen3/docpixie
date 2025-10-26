"""
Local conversation storage for the DocPixie CLI.

This module provides classes for managing the storage of conversations on the
local file system. Conversations are stored on a per-project basis within a
`.docpixie` directory.
"""

import json
import uuid
import os
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
from dataclasses import dataclass, asdict

from docpixie.models.agent import ConversationMessage


@dataclass
class ConversationMetadata:
    """A dataclass for storing metadata about a conversation."""
    id: str
    name: str
    working_directory: str
    created_at: str
    updated_at: str
    message_count: int
    indexed_documents: List[str]
    total_cost: float = 0.0


class ConversationStorage:
    """
    Manages the local storage of conversations.

    This class handles the creation, saving, loading, and deletion of
    conversation files, which are stored in a `.docpixie/conversations`
    directory within the current project.

    Attributes:
        base_path: The root path for the DocPixie CLI's local data.
        conversations_dir: The directory where conversations are stored.
        metadata_file: The file for storing metadata about all conversations.
        working_directory: The current working directory.
        current_conversation_id: The ID of the currently active conversation.
    """

    def __init__(self):
        """Initializes the `ConversationStorage`."""
        self.base_path = Path("./.docpixie")
        self.conversations_dir = self.base_path / "conversations"
        self.metadata_file = self.conversations_dir / "metadata.json"
        self.conversations_dir.mkdir(parents=True, exist_ok=True)
        self.working_directory = str(Path.cwd().resolve())
        self.current_conversation_id: Optional[str] = None
        self._load_metadata()

    def _load_metadata(self) -> Dict[str, ConversationMetadata]:
        """Loads conversation metadata from the metadata file."""
        if not self.metadata_file.exists():
            return {}
        try:
            with open(self.metadata_file, 'r') as f:
                data = json.load(f)
            return {
                conv_id: ConversationMetadata(**{**conv_data, 'total_cost': conv_data.get('total_cost', 0.0)})
                for conv_id, conv_data in data.items()
            }
        except Exception as e:
            print(f"Warning: Failed to load conversation metadata: {e}")
            return {}

    def _save_metadata(self, metadata: Dict[str, ConversationMetadata]):
        """Saves conversation metadata to the metadata file."""
        try:
            with open(self.metadata_file, 'w') as f:
                json.dump({cid: asdict(cm) for cid, cm in metadata.items()}, f, indent=2)
        except Exception as e:
            print(f"Error saving conversation metadata: {e}")

    def _conversation_file_path(self, conversation_id: str) -> Path:
        """Returns the file path for a specific conversation."""
        return self.conversations_dir / f"{conversation_id}.json"

    def _generate_conversation_name(self, messages: List[ConversationMessage]) -> str:
        """Generates a name for a conversation from its first user message."""
        first_user_message = next((msg for msg in messages if msg.role == "user"), None)
        if first_user_message:
            name = first_user_message.content.strip()[:50]
            return name + "..." if len(first_user_message.content) > 50 else name
        return f"Chat {datetime.now().strftime('%Y-%m-%d %H:%M')}"

    def create_new_conversation(self, indexed_documents: List[str] = None) -> str:
        """Creates a new conversation and returns its ID."""
        conversation_id = str(uuid.uuid4())
        now = datetime.now().isoformat()
        metadata = ConversationMetadata(
            id=conversation_id, name="New Chat", working_directory=self.working_directory,
            created_at=now, updated_at=now, message_count=0,
            indexed_documents=indexed_documents or [], total_cost=0.0
        )
        with open(self._conversation_file_path(conversation_id), 'w') as f:
            json.dump({"id": conversation_id, "metadata": asdict(metadata), "messages": []}, f, indent=2)
        all_metadata = self._load_metadata()
        all_metadata[conversation_id] = metadata
        self._save_metadata(all_metadata)
        self.current_conversation_id = conversation_id
        return conversation_id

    def save_conversation(self, conversation_id: str, messages: List[ConversationMessage], indexed_documents: List[str] = None):
        """Saves the messages of a conversation."""
        try:
            messages_data = []
            total_cost = 0.0
            for msg in messages:
                msg_cost = getattr(msg, 'cost', 0.0) or 0.0
                total_cost += msg_cost
                messages_data.append({
                    "role": msg.role, "content": msg.content,
                    "timestamp": msg.timestamp.isoformat(), "cost": msg_cost
                })
            all_metadata = self._load_metadata()
            now = datetime.now().isoformat()
            if conv_metadata := all_metadata.get(conversation_id):
                conv_metadata.updated_at = now
                conv_metadata.message_count = len(messages)
                conv_metadata.total_cost = total_cost
                if indexed_documents is not None:
                    conv_metadata.indexed_documents = indexed_documents
                if conv_metadata.name == "New Chat" and messages:
                    conv_metadata.name = self._generate_conversation_name(messages)
            else:
                conv_metadata = ConversationMetadata(
                    id=conversation_id, name=self._generate_conversation_name(messages),
                    working_directory=self.working_directory, created_at=now, updated_at=now,
                    message_count=len(messages), indexed_documents=indexed_documents or [],
                    total_cost=total_cost
                )
                all_metadata[conversation_id] = conv_metadata
            with open(self._conversation_file_path(conversation_id), 'w') as f:
                json.dump({"id": conversation_id, "metadata": asdict(conv_metadata), "messages": messages_data}, f, indent=2)
            self._save_metadata(all_metadata)
        except Exception as e:
            print(f"Error saving conversation: {e}")

    def load_conversation(self, conversation_id: str) -> Optional[tuple[ConversationMetadata, List[ConversationMessage]]]:
        """Loads a conversation from a file by its ID."""
        try:
            conversation_file = self._conversation_file_path(conversation_id)
            if not conversation_file.exists():
                return None
            with open(conversation_file, 'r') as f:
                data = json.load(f)
            metadata = ConversationMetadata(**data["metadata"])
            messages = [
                ConversationMessage(
                    role=msg_data["role"], content=msg_data["content"],
                    timestamp=datetime.fromisoformat(msg_data["timestamp"]), cost=msg_data.get("cost", 0.0)
                ) for msg_data in data["messages"]
            ]
            self.current_conversation_id = conversation_id
            return metadata, messages
        except Exception as e:
            print(f"Error loading conversation: {e}")
            return None

    def list_local_conversations(self) -> List[ConversationMetadata]:
        """Lists all conversations in the current working directory."""
        all_metadata = self._load_metadata()
        local_conversations = [md for md in all_metadata.values() if md.working_directory == self.working_directory]
        local_conversations.sort(key=lambda x: x.updated_at, reverse=True)
        return local_conversations

    def delete_conversation(self, conversation_id: str) -> bool:
        """Deletes a conversation by its ID."""
        try:
            if (conversation_file := self._conversation_file_path(conversation_id)).exists():
                conversation_file.unlink()
            all_metadata = self._load_metadata()
            if conversation_id in all_metadata:
                del all_metadata[conversation_id]
                self._save_metadata(all_metadata)
            if self.current_conversation_id == conversation_id:
                self.current_conversation_id = None
            return True
        except Exception as e:
            print(f"Error deleting conversation: {e}")
            return False

    def rename_conversation(self, conversation_id: str, new_name: str) -> bool:
        """Renames a conversation."""
        try:
            all_metadata = self._load_metadata()
            if conversation_id not in all_metadata:
                return False
            all_metadata[conversation_id].name = new_name
            all_metadata[conversation_id].updated_at = datetime.now().isoformat()
            if (conversation_file := self._conversation_file_path(conversation_id)).exists():
                with open(conversation_file, 'r+') as f:
                    data = json.load(f)
                    data["metadata"]["name"] = new_name
                    data["metadata"]["updated_at"] = all_metadata[conversation_id].updated_at
                    f.seek(0)
                    json.dump(data, f, indent=2)
                    f.truncate()
            self._save_metadata(all_metadata)
            return True
        except Exception as e:
            print(f"Error renaming conversation: {e}")
            return False

    def get_last_conversation(self) -> Optional[str]:
        """Returns the ID of the most recently updated conversation."""
        if conversations := self.list_local_conversations():
            return conversations[0].id
        return None