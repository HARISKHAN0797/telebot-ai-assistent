"""
Schemas for Telegram bot integration
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class TelegramUser(BaseModel):
    """Telegram user information"""
    model_config = ConfigDict(populate_by_name=True)
    id: int = Field(..., description="User ID")
    is_bot: bool = Field(False, description="Whether the user is a bot")
    first_name: Optional[str] = Field("User", description="User's first name")
    last_name: Optional[str] = Field(None, description="User's last name")
    username: Optional[str] = Field(None, description="User's username")


class TelegramChat(BaseModel):
    """Telegram chat information"""
    model_config = ConfigDict(populate_by_name=True)
    id: int = Field(..., description="Chat ID")
    type: str = Field("private", description="Chat type (private, group, etc.)")
    first_name: Optional[str] = Field(None, description="Chat first name")
    last_name: Optional[str] = Field(None, description="Chat last name")
    username: Optional[str] = Field(None, description="Chat username")


class TelegramMessage(BaseModel):
    """Telegram message object"""
    model_config = ConfigDict(populate_by_name=True)
    message_id: int = Field(0, description="Message ID")
    from_user: Optional[TelegramUser] = Field(None, alias="from", description="Sender")
    chat: TelegramChat = Field(..., description="Chat")
    date: int = Field(0, description="Date the message was sent")
    text: Optional[str] = Field(None, description="Message text")


class TelegramUpdate(BaseModel):
    """Telegram Update object sent via webhook"""
    model_config = ConfigDict(populate_by_name=True)
    update_id: int = Field(..., description="Update ID")
    message: Optional[TelegramMessage] = Field(None, description="Message")


class TelegramCommandRequest(BaseModel):
    """Legacy custom request format (kept for backward compatibility)"""
    user_id: int = Field(..., description="Telegram user ID")
    username: Optional[str] = Field(None, description="Telegram username")
    command: str = Field(..., description="Command sent by user")
    arguments: Optional[str] = Field(None, description="Command arguments")


class TelegramCommandResponse(BaseModel):
    success: bool
    message: str = Field(..., description="Response message to send to user")
    data: Optional[Dict[str, Any]] = Field(default=None, description="Additional data to return")
    reply_markup: Optional[Dict[str, Any]] = Field(default=None, description="Reply markup for keyboard")


class TelegramUserSession(BaseModel):
    user_id: int = Field(..., description="Telegram user ID")
    username: Optional[str] = Field(None, description="Telegram username")
    active_repository: Optional[str] = Field(None, description="Active repository URL")
    latest_changes: Optional[Dict[str, Any]] = Field(None, description="Latest generated changes")
    command_history: List[str] = Field(default_factory=list, description="Command history")
    last_activity: str = Field(..., description="Last activity timestamp")
    pending_action: Optional[str] = Field(None, description="Pending follow-up action")


class TelegramOutboundMessage(BaseModel):
    """Outbound message schema for sending messages to Telegram"""
    chat_id: int = Field(..., description="Telegram chat ID")
    text: str = Field(..., description="Message text to send")
    parse_mode: Optional[str] = Field("HTML", description="Parse mode for formatting")


class TelegramBotStatus(BaseModel):
    success: bool
    bot_status: str = Field(..., description="Bot status (active/inactive)")
    connected_users: int = Field(..., description="Number of connected users")
    active_sessions: int = Field(..., description="Number of active sessions")
    total_commands: int = Field(..., description="Total commands processed")
