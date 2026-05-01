import os
from typing import List, Optional
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    PROJECT_NAME: str = "Virtual Second-Hand Market"
    VERSION: str = "1.0.0"
    
    # LLM Settings
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-3.5-turbo")
    LLM_TEMPERATURE: float = float(os.getenv("LLM_TEMPERATURE", "0.7"))
    LLM_ENABLED: bool = os.getenv("LLM_ENABLED", "true").lower() == "true"
    LLM_MAX_RETRIES: int = int(os.getenv("LLM_MAX_RETRIES", "3"))
    LLM_TIMEOUT: int = int(os.getenv("LLM_TIMEOUT", "30"))
    
    # WebSocket Settings
    WS_HOST: str = os.getenv("WS_HOST", "localhost")
    WS_PORT: int = int(os.getenv("WS_PORT", "8765"))
    MAX_CONNECTIONS: int = int(os.getenv("MAX_CONNECTIONS", "1000"))
    WS_HEARTBEAT_INTERVAL: int = int(os.getenv("WS_HEARTBEAT_INTERVAL", "30"))
    
    # Database Settings
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./data/market.db")
    DB_POOL_SIZE: int = int(os.getenv("DB_POOL_SIZE", "10"))
    DB_MAX_OVERFLOW: int = int(os.getenv("DB_MAX_OVERFLOW", "20"))
    
    # Data Persistence Settings
    DATA_SAVE_ENABLED: bool = os.getenv("DATA_SAVE_ENABLED", "true").lower() == "true"
    DATA_SAVE_INTERVAL: int = int(os.getenv("DATA_SAVE_INTERVAL", "60"))
    DATA_FILE_PATH: str = os.getenv("DATA_FILE_PATH", "./data/transactions.json")
    LOG_FILE_PATH: str = os.getenv("LOG_FILE_PATH", "./logs/market.log")
    
    # Agent Settings
    MAX_NEGOTIATION_ROUNDS: int = int(os.getenv("MAX_NEGOTIATION_ROUNDS", "10"))
    DEFAULT_AGENT_PERSONALITIES: List[str] = ["stingy", "generous", "rational", "impulsive"]
    MIN_BUYER_BUDGET: float = float(os.getenv("MIN_BUYER_BUDGET", "500"))
    MAX_BUYER_BUDGET: float = float(os.getenv("MAX_BUYER_BUDGET", "15000"))
    MIN_PRODUCT_PRICE: float = float(os.getenv("MIN_PRODUCT_PRICE", "100"))
    MAX_PRODUCT_PRICE: float = float(os.getenv("MAX_PRODUCT_PRICE", "10000"))
    
    # Concurrency Settings
    MAX_CONCURRENT_NEGOTIATIONS: int = int(os.getenv("MAX_CONCURRENT_NEGOTIATIONS", "10"))
    NEGOTIATION_TIMEOUT: int = int(os.getenv("NEGOTIATION_TIMEOUT", "120"))
    TASK_QUEUE_SIZE: int = int(os.getenv("TASK_QUEUE_SIZE", "100"))
    
    # Matching Settings
    MATCH_SCORE_THRESHOLD: float = float(os.getenv("MATCH_SCORE_THRESHOLD", "0.5"))
    MATCH_MAX_RESULTS: int = int(os.getenv("MATCH_MAX_RESULTS", "15"))
    MATCH_ENABLE_CATEGORY_FILTER: bool = os.getenv("MATCH_ENABLE_CATEGORY_FILTER", "true").lower() == "true"
    MATCH_CATEGORY_WEIGHT: float = float(os.getenv("MATCH_CATEGORY_WEIGHT", "0.25"))
    MATCH_PRICE_WEIGHT: float = float(os.getenv("MATCH_PRICE_WEIGHT", "0.35"))
    MATCH_PERSONALITY_WEIGHT: float = float(os.getenv("MATCH_PERSONALITY_WEIGHT", "0.15"))
    
    # Visualization Settings
    HEATMAP_UPDATE_INTERVAL: int = int(os.getenv("HEATMAP_UPDATE_INTERVAL", "60"))
    MAX_TRANSACTIONS_TO_DISPLAY: int = int(os.getenv("MAX_TRANSACTIONS_TO_DISPLAY", "1000"))
    CHART_THEME: str = os.getenv("CHART_THEME", "plotly_white")
    
    # Logging Settings
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_ENABLE_FILE: bool = os.getenv("LOG_ENABLE_FILE", "true").lower() == "true"
    LOG_MAX_BYTES: int = int(os.getenv("LOG_MAX_BYTES", "10485760"))
    LOG_BACKUP_COUNT: int = int(os.getenv("LOG_BACKUP_COUNT", "5"))
    
    # Simulation Settings
    SIMULATION_DEFAULT_PRODUCTS: int = int(os.getenv("SIMULATION_DEFAULT_PRODUCTS", "10"))
    SIMULATION_DEFAULT_BUYERS: int = int(os.getenv("SIMULATION_DEFAULT_BUYERS", "20"))
    SIMULATION_DEFAULT_BUDGET: float = float(os.getenv("SIMULATION_DEFAULT_BUDGET", "5000"))

settings = Settings()
