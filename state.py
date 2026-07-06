"""
Shared application state for Blessware.
Kept in its own module to avoid circular imports.
"""
from typing import Dict, Optional
from telebot.async_telebot import AsyncTeleBot


class BotState:
    """Runtime state shared across modules."""

    def __init__(self) -> None:
        # Feature toggles
        self.autoroulette_enabled: bool = False
        self.antiafk_enabled: bool = False
        self.autolottery_enabled: bool = False
        # Whether we are mid-enter_server workflow
        self.entered: bool = False

        # Bot instances
        self.bot: Optional[AsyncTeleBot] = None
        self.bot2: Optional[AsyncTeleBot] = None

        # User-provided values
        self.password: Optional[str] = None
        self.server: Optional[str] = None
        self.coords_data: Dict = {}
        self.current_user_id: Optional[int] = None

        # OCR cache: { (text, region) -> (x, y) | None }
        self.text_cache: Dict = {}


# Module-level singleton
state = BotState()
