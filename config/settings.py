import os
from typing import List, Optional
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

load_dotenv()


class Settings(BaseSettings):
    PROJECT_NAME: str = "Virtual Second-Hand Market"
    VERSION: str = "3.0.0"
    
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
    
    # Data Recovery Settings
    DATA_RECOVERY_ENABLED: bool = os.getenv("DATA_RECOVERY_ENABLED", "true").lower() == "true"
    DATA_RECOVERY_AUTO_ON_STARTUP: bool = os.getenv("DATA_RECOVERY_AUTO_ON_STARTUP", "true").lower() == "true"
    DATA_BACKUP_ON_RECOVERY: bool = os.getenv("DATA_BACKUP_ON_RECOVERY", "true").lower() == "true"
    
    # Credit System Settings
    CREDIT_SYSTEM_ENABLED: bool = os.getenv("CREDIT_SYSTEM_ENABLED", "true").lower() == "true"
    CREDIT_IMPACT_NEGOTIATION: bool = os.getenv("CREDIT_IMPACT_NEGOTIATION", "true").lower() == "true"
    MIN_TRANSACTIONS_FOR_RATING: int = int(os.getenv("MIN_TRANSACTIONS_FOR_RATING", "3"))
    CREDIT_SUCCESS_WEIGHT: float = float(os.getenv("CREDIT_SUCCESS_WEIGHT", "0.30"))
    CREDIT_EFFICIENCY_WEIGHT: float = float(os.getenv("CREDIT_EFFICIENCY_WEIGHT", "0.20"))
    CREDIT_PRICE_WEIGHT: float = float(os.getenv("CREDIT_PRICE_WEIGHT", "0.20"))
    CREDIT_CONSISTENCY_WEIGHT: float = float(os.getenv("CREDIT_CONSISTENCY_WEIGHT", "0.15"))
    CREDIT_RECENCY_WEIGHT: float = float(os.getenv("CREDIT_RECENCY_WEIGHT", "0.15"))
    
    # Price Prediction Settings
    PRICE_PREDICTION_ENABLED: bool = os.getenv("PRICE_PREDICTION_ENABLED", "true").lower() == "true"
    PRICE_PREDICTION_HISTORY_MIN: int = int(os.getenv("PRICE_PREDICTION_HISTORY_MIN", "5"))
    PRICE_PREDICTION_MA_WINDOW: int = int(os.getenv("PRICE_PREDICTION_MA_WINDOW", "20"))
    PRICE_PREDICTION_ALPHA: float = float(os.getenv("PRICE_PREDICTION_ALPHA", "0.3"))
    PRICE_PREDICTION_IMPACT_STRATEGY: bool = os.getenv("PRICE_PREDICTION_IMPACT_STRATEGY", "true").lower() == "true"
    
    # Risk Monitoring Settings
    RISK_MONITORING_ENABLED: bool = os.getenv("RISK_MONITORING_ENABLED", "true").lower() == "true"
    RISK_ESCALATE_THRESHOLD: float = float(os.getenv("RISK_ESCALATE_THRESHOLD", "0.60"))
    RISK_PRICE_ANOMALY_HIGH: float = float(os.getenv("RISK_PRICE_ANOMALY_HIGH", "1.25"))
    RISK_PRICE_ANOMALY_LOW: float = float(os.getenv("RISK_PRICE_ANOMALY_LOW", "0.70"))
    RISK_NOTIFY_ON_WARNING: bool = os.getenv("RISK_NOTIFY_ON_WARNING", "true").lower() == "true"
    
    # Tag Matching Settings
    TAG_MATCHING_ENABLED: bool = os.getenv("TAG_MATCHING_ENABLED", "true").lower() == "true"
    TAG_MATCH_WEIGHT_IN_TOTAL: float = float(os.getenv("TAG_MATCH_WEIGHT_IN_TOTAL", "0.30"))
    TAG_DIMENSION_BRAND_WEIGHT: float = float(os.getenv("TAG_DIMENSION_BRAND_WEIGHT", "0.20"))
    TAG_DIMENSION_MODEL_WEIGHT: float = float(os.getenv("TAG_DIMENSION_MODEL_WEIGHT", "0.18"))
    TAG_DIMENSION_CONDITION_WEIGHT: float = float(os.getenv("TAG_DIMENSION_CONDITION_WEIGHT", "0.12"))
    TAG_DIMENSION_FEATURE_WEIGHT: float = float(os.getenv("TAG_DIMENSION_FEATURE_WEIGHT", "0.08"))
    
    # Style Learning Settings
    STYLE_LEARNING_ENABLED: bool = os.getenv("STYLE_LEARNING_ENABLED", "true").lower() == "true"
    STYLE_LEARNING_MIN_RECORDS: int = int(os.getenv("STYLE_LEARNING_MIN_RECORDS", "3"))
    STYLE_ADAPTATION_ENABLED: bool = os.getenv("STYLE_ADAPTATION_ENABLED", "true").lower() == "true"
    STYLE_MAX_STORED_RECORDS: int = int(os.getenv("STYLE_MAX_STORED_RECORDS", "5000"))
    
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

    # Trading Mode Settings
    AUCTION_ENABLED: bool = os.getenv("AUCTION_ENABLED", "true").lower() == "true"
    AUCTION_DEFAULT_TYPE: str = os.getenv("AUCTION_DEFAULT_TYPE", "english")
    AUCTION_DEFAULT_BIDDER_COUNT: int = int(os.getenv("AUCTION_DEFAULT_BIDDER_COUNT", "4"))
    AUCTION_DEFAULT_MAX_ROUNDS: int = int(os.getenv("AUCTION_DEFAULT_MAX_ROUNDS", "20"))
    AUCTION_MIN_INCREMENT: float = float(os.getenv("AUCTION_MIN_INCREMENT", "0.02"))
    AUCTION_DUTCH_DECREMENT: float = float(os.getenv("AUCTION_DUTCH_DECREMENT", "0.05"))

    GROUP_BUY_ENABLED: bool = os.getenv("GROUP_BUY_ENABLED", "true").lower() == "true"
    GROUP_BUY_MIN_PARTICIPANTS: int = int(os.getenv("GROUP_BUY_MIN_PARTICIPANTS", "3"))
    GROUP_BUY_MAX_PARTICIPANTS: int = int(os.getenv("GROUP_BUY_MAX_PARTICIPANTS", "50"))
    GROUP_BUY_DEFAULT_DURATION_HOURS: int = int(os.getenv("GROUP_BUY_DEFAULT_DURATION_HOURS", "24"))

    # Review System Settings
    REVIEW_SYSTEM_ENABLED: bool = os.getenv("REVIEW_SYSTEM_ENABLED", "true").lower() == "true"
    REVIEW_AUTO_ON_DEAL: bool = os.getenv("REVIEW_AUTO_ON_DEAL", "true").lower() == "true"

    # Authenticity Verification Settings
    AUTHENTICITY_VERIFICATION_ENABLED: bool = os.getenv("AUTHENTICITY_VERIFICATION_ENABLED", "true").lower() == "true"
    AUTHENTICITY_AUTO_ON_PUBLISH: bool = os.getenv("AUTHENTICITY_AUTO_ON_PUBLISH", "true").lower() == "true"

    # Negotiation Replay Settings
    REPLAY_ENABLED: bool = os.getenv("REPLAY_ENABLED", "true").lower() == "true"
    REPLAY_MAX_EVENTS: int = int(os.getenv("REPLAY_MAX_EVENTS", "500"))

    # Multilingual Settings
    MULTILINGUAL_ENABLED: bool = os.getenv("MULTILINGUAL_ENABLED", "true").lower() == "true"
    MULTILINGUAL_DEFAULT_LANGUAGE: str = os.getenv("MULTILINGUAL_DEFAULT_LANGUAGE", "zh-CN")

    # Publisher Agent Settings
    PUBLISHER_AGENT_ENABLED: bool = os.getenv("PUBLISHER_AGENT_ENABLED", "true").lower() == "true"
    PUBLISHER_AUTO_PUBLISH_COUNT: int = int(os.getenv("PUBLISHER_AUTO_PUBLISH_COUNT", "5"))

settings = Settings()
