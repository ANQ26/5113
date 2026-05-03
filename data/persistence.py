"""
数据持久化模块
用于保存交易记录、谈判历史等数据
"""
import json
import os
import threading
import asyncio
from datetime import datetime
from typing import Dict, Any, List, Optional
from pathlib import Path
import logging

from config.settings import settings


logger = logging.getLogger(__name__)


class DataPersistenceManager:
    def __init__(self):
        self._enabled = settings.DATA_SAVE_ENABLED
        self._file_path = Path(settings.DATA_FILE_PATH)
        self._lock = threading.RLock()
        
        self._transactions: List[Dict[str, Any]] = []
        self._negotiations: List[Dict[str, Any]] = []
        self._agents: Dict[str, Dict[str, Any]] = {}
        
        self._auto_save_task: Optional[asyncio.Task] = None
        self._running = False
        
        self._ensure_directory_exists()
        self._load_from_file()
    
    def _ensure_directory_exists(self):
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            logger.info(f"数据目录已创建: {self._file_path.parent}")
        except Exception as e:
            logger.error(f"创建数据目录失败: {e}")
    
    def _load_from_file(self):
        if not self._enabled:
            return
        
        if not self._file_path.exists():
            logger.info(f"数据文件不存在，将创建新文件: {self._file_path}")
            return
        
        try:
            with self._lock:
                with open(self._file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                
                self._transactions = data.get('transactions', [])
                self._negotiations = data.get('negotiations', [])
                self._agents = data.get('agents', {})
                
                logger.info(f"已加载数据: 交易记录 {len(self._transactions)} 条, 谈判记录 {len(self._negotiations)} 条")
        except json.JSONDecodeError as e:
            logger.error(f"解析数据文件失败: {e}")
            self._transactions = []
            self._negotiations = []
            self._agents = {}
        except Exception as e:
            logger.error(f"加载数据文件失败: {e}")
    
    def save_to_file(self) -> bool:
        if not self._enabled:
            return False
        
        try:
            with self._lock:
                data = {
                    'version': '1.0',
                    'exported_at': datetime.now().isoformat(),
                    'transactions': self._transactions,
                    'negotiations': self._negotiations,
                    'agents': self._agents,
                    'statistics': {
                        'total_transactions': len(self._transactions),
                        'total_negotiations': len(self._negotiations),
                        'total_agents': len(self._agents)
                    }
                }
                
                with open(self._file_path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2, default=str)
                
                logger.info(f"数据已保存到: {self._file_path}")
                return True
        except Exception as e:
            logger.error(f"保存数据失败: {e}")
            return False
    
    def add_transaction(self, transaction: Dict[str, Any]) -> bool:
        if not self._enabled:
            return False
        
        try:
            transaction_record = {
                'id': transaction.get('transaction_id', f'tx_{datetime.now().timestamp()}'),
                'product_id': transaction.get('product_id'),
                'product_name': transaction.get('product_name'),
                'product_category': transaction.get('product_category'),
                'buyer_id': transaction.get('buyer_id'),
                'buyer_personality': transaction.get('buyer_personality'),
                'seller_id': transaction.get('seller_id'),
                'seller_personality': transaction.get('seller_personality'),
                'initial_price': transaction.get('initial_price'),
                'final_price': transaction.get('final_price'),
                'price_difference': transaction.get('price_difference'),
                'price_discount_percent': transaction.get('price_discount_percent'),
                'negotiation_rounds': transaction.get('negotiation_rounds'),
                'negotiation_duration_seconds': transaction.get('negotiation_duration_seconds'),
                'timestamp': transaction.get('timestamp', datetime.now().isoformat()),
                'status': 'completed'
            }
            
            with self._lock:
                self._transactions.append(transaction_record)
            
            logger.info(f"已记录交易: {transaction_record['id']} - {transaction_record['product_name']}")
            return True
        except Exception as e:
            logger.error(f"添加交易记录失败: {e}")
            return False
    
    def add_negotiation(self, negotiation: Dict[str, Any]) -> bool:
        if not self._enabled:
            return False
        
        try:
            negotiation_record = {
                'id': negotiation.get('negotiation_id', f'neg_{datetime.now().timestamp()}'),
                'product_id': negotiation.get('product_id'),
                'product_name': negotiation.get('product_name'),
                'buyer_id': negotiation.get('buyer_id'),
                'seller_id': negotiation.get('seller_id'),
                'success': negotiation.get('success', False),
                'final_price': negotiation.get('final_price'),
                'winner': negotiation.get('winner'),
                'total_rounds': negotiation.get('total_rounds', 0),
                'total_messages': negotiation.get('total_messages', 0),
                'price_history': negotiation.get('price_history', []),
                'started_at': negotiation.get('started_at'),
                'ended_at': negotiation.get('ended_at'),
                'duration_seconds': negotiation.get('duration_seconds'),
                'timestamp': datetime.now().isoformat()
            }
            
            with self._lock:
                self._negotiations.append(negotiation_record)
            
            status = "成功" if negotiation_record['success'] else "失败"
            logger.info(f"已记录谈判: {negotiation_record['id']} - {status}")
            return True
        except Exception as e:
            logger.error(f"添加谈判记录失败: {e}")
            return False
    
    def add_agent(self, agent_id: str, agent_data: Dict[str, Any]) -> bool:
        if not self._enabled:
            return False
        
        try:
            agent_record = {
                'agent_id': agent_id,
                'name': agent_data.get('name'),
                'role': agent_data.get('role'),
                'personality': agent_data.get('personality'),
                'initial_budget': agent_data.get('initial_budget'),
                'current_budget': agent_data.get('current_budget'),
                'total_deals': agent_data.get('total_deals', 0),
                'total_negotiations': agent_data.get('total_negotiations', 0),
                'created_at': agent_data.get('created_at', datetime.now().isoformat()),
                'last_updated': datetime.now().isoformat()
            }
            
            with self._lock:
                self._agents[agent_id] = agent_record
            
            logger.info(f"已记录智能体: {agent_id} - {agent_record['name']}")
            return True
        except Exception as e:
            logger.error(f"添加智能体记录失败: {e}")
            return False
    
    def get_transactions(self, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
        with self._lock:
            return self._transactions[offset:offset + limit]
    
    def get_negotiations(self, limit: int = 100, offset: int = 0) -> List[Dict[str, Any]]:
        with self._lock:
            return self._negotiations[offset:offset + limit]
    
    def get_agent(self, agent_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            return self._agents.get(agent_id)
    
    def get_statistics(self) -> Dict[str, Any]:
        with self._lock:
            transactions = self._transactions
            negotiations = self._negotiations
        
        success_count = sum(1 for n in negotiations if n.get('success', False))
        total_amount = sum(t.get('final_price', 0) for t in transactions)
        
        return {
            'total_transactions': len(transactions),
            'total_negotiations': len(negotiations),
            'successful_negotiations': success_count,
            'success_rate': success_count / len(negotiations) if negotiations else 0,
            'total_transaction_amount': total_amount,
            'average_transaction_amount': total_amount / len(transactions) if transactions else 0,
            'total_agents': len(self._agents)
        }
    
    async def start_auto_save(self):
        if not self._enabled:
            logger.info("数据持久化未启用，跳过自动保存")
            return
        
        if self._running:
            return
        
        self._running = True
        logger.info(f"启动自动保存，间隔: {settings.DATA_SAVE_INTERVAL} 秒")
        
        async def auto_save_loop():
            while self._running:
                try:
                    await asyncio.sleep(settings.DATA_SAVE_INTERVAL)
                    self.save_to_file()
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"自动保存循环错误: {e}")
        
        self._auto_save_task = asyncio.create_task(auto_save_loop())
    
    async def stop_auto_save(self):
        self._running = False
        
        if self._auto_save_task:
            self._auto_save_task.cancel()
            try:
                await self._auto_save_task
            except asyncio.CancelledError:
                pass
        
        self.save_to_file()
        logger.info("自动保存已停止")
    
    def clear_all(self):
        with self._lock:
            self._transactions.clear()
            self._negotiations.clear()
            self._agents.clear()
        
        logger.warning("所有数据已清除")
    
    def export_to_json(self, export_path: str = None) -> str:
        export_file = Path(export_path) if export_path else self._file_path
        
        try:
            with self._lock:
                data = {
                    'version': '1.0',
                    'exported_at': datetime.now().isoformat(),
                    'transactions': self._transactions,
                    'negotiations': self._negotiations,
                    'agents': self._agents
                }
                
                export_file.parent.mkdir(parents=True, exist_ok=True)
                with open(export_file, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2, default=str)
                
                logger.info(f"数据已导出到: {export_file}")
                return str(export_file)
        except Exception as e:
            logger.error(f"导出数据失败: {e}")
            return ""


data_persistence = DataPersistenceManager()
