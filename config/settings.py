import os
from typing import List
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    PROJECT_NAME: str = "Virtual Second-Hand Market"
    VERSION: str = "1.0.0"
    
    # LLM Settings
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-3.5-turbo")
    LLM_TEMPERATURE: float = 0.7
    
    # WebSocket Settings
    WS_HOST: str = os.getenv("WS_HOST", "localhost")
    WS_PORT: int = int(os.getenv("WS_PORT", "8765"))
    MAX_CONNECTIONS: int = 1000
    
    # Database Settings
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./data/market.db")
    
    # Agent Settings
    MAX_NEGOTIATION_ROUNDS: int = 10
    DEFAULT_AGENT_PERSONALITIES: List[str] = ["stingy", "generous", "rational", "impulsive"]
    
    # Matching Settings
    MATCH_SCORE_THRESHOLD: float = 0.5
    
    # Visualization Settings
    HEATMAP_UPDATE_INTERVAL: int = 60  # seconds
    MAX_TRANSACTIONS_TO_DISPLAY: int = 1000

settings = Settings()
