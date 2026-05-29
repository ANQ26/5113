"""
离线交易记录恢复功能
用于从持久化存储中恢复交易历史、智能体状态、学习数据等，确保系统重启后可以恢复到之前的状态
"""
import json
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple
from collections import defaultdict
import threading
import logging
import hashlib

from config.settings import settings
from agents.credit import credit_scoring_engine, CreditRating
from analysis.price_prediction import price_predictor, TransactionType
from analysis.risk_monitor import risk_warning_engine
from negotiation.style_learner import negotiation_style_learner


logger = logging.getLogger(__name__)


class DataRecoveryStatus(str):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


class RecoveryResult(BaseModel):
    status: DataRecoveryStatus
    total_records_found: int = 0
    records_recovered: int = 0
    records_failed: int = 0
    
    credit_profiles_recovered: int = 0
    price_history_recovered: int = 0
    negotiation_history_recovered: int = 0
    conflict_records_recovered: int = 0
    
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    
    recovery_timestamp: datetime = Field(default_factory=datetime.now)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "total_records_found": self.total_records_found,
            "records_recovered": self.records_recovered,
            "records_failed": self.records_failed,
            "credit_profiles_recovered": self.credit_profiles_recovered,
            "price_history_recovered": self.price_history_recovered,
            "negotiation_history_recovered": self.negotiation_history_recovered,
            "conflict_records_recovered": self.conflict_records_recovered,
            "errors": self.errors[:10],
            "warnings": self.warnings[:10],
            "recovery_timestamp": self.recovery_timestamp.isoformat()
        }


class DataChecksum:
    def __init__(self):
        self._checksums: Dict[str, str] = {}
        self._lock = threading.Lock()
    
    def calculate_checksum(self, data: Dict[str, Any]) -> str:
        json_str = json.dumps(data, sort_keys=True, ensure_ascii=True)
        return hashlib.sha256(json_str.encode()).hexdigest()
    
    def verify_data_integrity(self,
                          data: Dict[str, Any],
                          stored_checksum: Optional[str] = None) -> Tuple[bool, str]:
        try:
            actual_checksum = self.calculate_checksum(data)
            
            if stored_checksum and actual_checksum != stored_checksum:
                return False, f"校验和不匹配: 期望 {stored_checksum[:16]}..., 实际 {actual_checksum[:16]}..."
            
            version = data.get('version', '0.0')
            if version not in ['1.0', '1.1']:
                return False, f"不支持的数据版本: {version}"
            
            transactions = data.get('transactions', [])
            negotiations = data.get('negotiations', [])
            agents = data.get('agents', {})
            
            if isinstance(transactions, list) and \
               isinstance(negotiations, list) and \
               isinstance(agents, dict):
                return True, "数据结构验证通过"
            else:
                return False, "数据结构类型错误"
                
        except Exception as e:
            return False, f"验证过程出错: {str(e)}"


class DataRecoveryManager:
    def __init__(self):
        self._file_path = Path(settings.DATA_FILE_PATH)
        self._backup_dir = Path(settings.DATA_FILE_PATH).parent / "backups"
        self._checksum = DataChecksum()
        
        self._recovery_status: Optional[RecoveryResult] = None
        self._lock = threading.RLock()
        
        self._ensure_directories()
    
    def _ensure_directories(self):
        try:
            self._file_path.parent.mkdir(parents=True, exist_ok=True)
            self._backup_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            logger.error(f"创建目录失败: {e}")
    
    def recover_all(self, backup_first: bool = True) -> RecoveryResult:
        with self._lock:
            result = RecoveryResult(
                status=DataRecoveryStatus.IN_PROGRESS
            )
            
            try:
                if backup_first:
                    self._create_backup()
                
                if not self._file_path.exists():
                    logger.info(f"开始从 {self._file_path} 恢复数据")
                    
                    with open(self._file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    
                    is_valid, validation_msg = self._checksum.verify_data_integrity(data)
                    if not is_valid:
                        result.warnings.append(f"数据完整性警告: {validation_msg}")
                    
                    transactions = data.get('transactions', [])
                    negotiations = data.get('negotiations', [])
                    agents = data.get('agents', {})
                    
                    result.total_records_found = (
                        len(transactions) + 
                        len(negotiations) + 
                        len(agents)
                    )
                    
                    logger.info(f"找到 {len(transactions)} 条交易记录, {len(negotiations)} 条谈判记录, {len(agents)} 个智能体")
                    
                    credit_count = self._recover_credit_profiles(agents, transactions, negotiations, result)
                    result.credit_profiles_recovered = credit_count
                    
                    price_count = self._recover_price_history(transactions, negotiations, result)
                    result.price_history_recovered = price_count
                    
                    nego_count = self._recover_negotiation_history(negotiations, result)
                    result.negotiation_history_recovered = nego_count
                    
                    result.records_recovered = credit_count + price_count + nego_count
                    result.records_failed = result.total_records_found - result.records_recovered
                    
                    if result.records_recovered > 0:
                        if result.records_failed == 0:
                            result.status = DataRecoveryStatus.COMPLETED
                        else:
                            result.status = DataRecoveryStatus.PARTIAL
                    else:
                        result.status = DataRecoveryStatus.FAILED
                    
                    self._recovery_status = result
                    
                    logger.info(f"数据恢复完成: 成功 {result.records_recovered}, 失败 {result.records_failed}")
                    
                else:
                    result.status = DataRecoveryStatus.COMPLETED
                    result.warnings.append(f"数据文件不存在: {self._file_path}")
                    logger.info("数据文件不存在，跳过恢复完成（新系统启动")
                    
            except Exception as e:
                result.status = DataRecoveryStatus.FAILED
                result.errors.append(f"恢复过程出错: {str(e)}")
                logger.error(f"数据恢复失败: {e}", exc_info=True)
            
            self._recovery_status = result
            return result
    
    def _recover_credit_profiles(self,
                                   agents: Dict[str, Dict],
                                   transactions: List[Dict],
                                   negotiations: List[Dict],
                                   result: RecoveryResult) -> int:
        recovered = 0
        
        try:
            all_profiles: Dict[str, Dict] = {}
            
            for agent_id, agent_data in agents.items():
                try:
                    personality = agent_data.get('personality', 'rational')
                    role = agent_data.get('role', 'unknown')
                    name = agent_data.get('name', f"Agent_{agent_id[:8]}")
                    
                    profile = {
                        "agent_id": agent_id,
                        "agent_name": name,
                        "agent_role": role,
                        "personality_type": personality,
                        "credit_score": 50.0,
                        "total_transactions": 0,
                        "successful_transactions": 0,
                        "failed_transactions": 0,
                        "total_negotiation_rounds": 0,
                        "total_negotiation_duration": 0.0,
                        "total_initial_value": 0.0,
                        "total_final_value": 0.0,
                        "avg_price_ratio": 0.0
                    }
                    
                    all_profiles[agent_id] = profile
                    
                except Exception as e:
                    result.warnings.append(f"处理智能体 {agent_id} 时出错: {e}")
                    continue
            
            for tx in transactions:
                try:
                    buyer_id = tx.get('buyer_id')
                    seller_id = tx.get('seller_id')
                    
                    if buyer_id and buyer_id in all_profiles:
                        self._update_profile_from_transaction(all_profiles[buyer_id], tx, 'buyer')
                    
                    if seller_id and seller_id in all_profiles:
                        self._update_profile_from_transaction(all_profiles[seller_id], tx, 'seller')
                        
                except Exception as e:
                    result.warnings.append(f"处理交易记录时出错: {e}")
                    continue
            
            for neg in negotiations:
                try:
                    buyer_id = neg.get('buyer_id')
                    seller_id = neg.get('seller_id')
                    success = neg.get('success', False)
                    rounds = neg.get('total_rounds', 0)
                    duration = neg.get('duration_seconds', 0)
                    
                    for agent_id, role in [(buyer_id, 'buyer'), (seller_id, 'seller')]:
                        if agent_id and agent_id in all_profiles:
                            profile = all_profiles[agent_id]
                            profile['total_negotiation_rounds'] += rounds
                            profile['total_negotiation_duration'] += duration
                            
                except Exception as e:
                    result.warnings.append(f"处理谈判记录时出错: {e}")
                    continue
            
            imported = credit_scoring_engine.import_profiles(list(all_profiles.values()))
            recovered = imported
            
            logger.info(f"恢复了 {recovered} 个信用档案")
            
        except Exception as e:
            result.errors.append(f"恢复信用档案失败: {str(e)}")
            logger.error(f"恢复信用档案失败: {e}", exc_info=True)
        
        return recovered
    
    def _update_profile_from_transaction(self, profile: Dict, tx: Dict, role: str):
        profile['total_transactions'] += 1
        profile['successful_transactions'] += 1
        
        initial_price = tx.get('initial_price', 0)
        final_price = tx.get('final_price', 0)
        
        profile['total_initial_value'] += initial_price
        profile['total_final_value'] += final_price
        
        if profile['total_initial_value'] > 0:
            profile['avg_price_ratio'] = profile['total_final_value'] / profile['total_initial_value']
        
        profile['agent_role'] = role
    
    def _recover_price_history(self,
                                transactions: List[Dict],
                                negotiations: List[Dict],
                                result: RecoveryResult) -> int:
        recovered = 0
        
        try:
            price_data = {
                "categories": defaultdict(list),
                "all_transactions": []
            }
            
            for tx in transactions:
                try:
                    product_category = tx.get('product_category', 'other')
                    final_price = tx.get('final_price', 0)
                    
                    if final_price <= 0:
                        continue
                    
                    point = {
                        "timestamp": tx.get('timestamp', datetime.now().isoformat()),
                        "price": final_price,
                        "product_category": product_category,
                        "product_id": tx.get('product_id'),
                        "transaction_type": TransactionType.SALE,
                        "was_successful": True
                    }
                    
                    price_data["categories"][product_category].append(point)
                    price_data["all_transactions"].append(point)
                    recovered += 1
                    
                except Exception as e:
                    result.warnings.append(f"处理交易价格记录时出错: {e}")
                    continue
            
            for neg in negotiations:
                try:
                    final_price = neg.get('final_price')
                    if not final_price or final_price <= 0:
                        continue
                    
                    success = neg.get('success', False)
                    
                    point = {
                        "timestamp": neg.get('timestamp', datetime.now().isoformat()),
                        "price": final_price,
                        "product_category": "other",
                        "product_id": neg.get('product_id'),
                        "transaction_type": TransactionType.NEGOTIATION,
                        "was_successful": success
                    }
                    
                    price_data["all_transactions"].append(point)
                    recovered += 1
                    
                except Exception as e:
                    result.warnings.append(f"处理谈判价格记录时出错: {e}")
                    continue
            
            imported = price_predictor.import_data(price_data)
            logger.info(f"恢复了 {imported} 条价格历史记录")
            
        except Exception as e:
            result.errors.append(f"恢复价格历史失败: {str(e)}")
            logger.error(f"恢复价格历史失败: {e}", exc_info=True)
        
        return recovered
    
    def _recover_negotiation_history(self,
                                      negotiations: List[Dict],
                                      result: RecoveryResult) -> int:
        recovered = 0
        
        try:
            learner_data = {
                "negotiation_records": [],
                "counterpart_profiles": {},
                "strategy_effectiveness": {},
                "agent_adaptations": {}
            }
            
            for neg in negotiations:
                try:
                    neg_id = neg.get('id', neg.get('negotiation_id'))
                    if not neg_id:
                        continue
                    
                    buyer_id = neg.get('buyer_id', 'unknown_buyer')
                    seller_id = neg.get('seller_id', 'unknown_seller')
                    product_id = neg.get('product_id', 'unknown_product')
                    
                    success = neg.get('success', False)
                    final_price = neg.get('final_price', 0)
                    rounds = neg.get('total_rounds', 0)
                    duration = neg.get('duration_seconds', 0)
                    
                    price_history = neg.get('price_history', [])
                    agent_opening = 0
                    counterpart_opening = 0
                    concessions = []
                    
                    if price_history and len(price_history) > 0:
                        first_round = price_history[0]
                        if isinstance(first_round, dict):
                            agent_opening = first_round.get('buyer_offer', first_round.get('seller_offer', 0))
                            counterpart_opening = first_round.get('seller_offer', first_round.get('buyer_offer', 0))
                        
                        for i, round_data in enumerate(price_history[:-1]):
                            next_round = price_history[i + 1]
                            if isinstance(round_data, dict) and isinstance(next_round, dict):
                                buyer_change = next_round.get('buyer_offer', 0) - round_data.get('buyer_offer', 0)
                                seller_change = next_round.get('seller_offer', 0) - round_data.get('seller_offer', 0)
                                if buyer_change > 0:
                                    concessions.append(buyer_change)
                                if seller_change < 0:
                                    concessions.append(abs(seller_change))
                    
                    record_data = {
                        "negotiation_id": neg_id,
                        "agent_id": buyer_id,
                        "agent_role": "buyer",
                        "counterpart_id": seller_id,
                        "product_category": "other",
                        "product_id": product_id,
                        "initial_price": final_price,
                        "final_price": final_price,
                        "target_price": final_price * 0.9,
                        "agent_opening_offer": agent_opening,
                        "counterpart_opening_offer": counterpart_opening,
                        "negotiation_rounds": rounds,
                        "negotiation_duration_seconds": duration,
                        "success": success,
                        "was_initiator": True,
                        "agent_personality": "rational",
                        "strategies_used": [],
                        "concessions_made": concessions,
                        "concessions_received": []
                    }
                    
                    learner_data["negotiation_records"].append(record_data)
                    recovered += 1
                    
                except Exception as e:
                    result.warnings.append(f"处理谈判记录 {neg.get('id')} 时出错: {e}")
                    continue
            
            imported = negotiation_style_learner.import_data(learner_data)
            logger.info(f"恢复了 {imported} 条谈判学习记录")
            
        except Exception as e:
            result.errors.append(f"恢复谈判历史失败: {str(e)}")
            logger.error(f"恢复谈判历史失败: {e}", exc_info=True)
        
        return recovered
    
    def _create_backup(self) -> bool:
        try:
            if not self._file_path.exists():
                return True
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_filename = f"market_data_backup_{timestamp}.json"
            backup_path = self._backup_dir / backup_filename
            
            import shutil
            shutil.copy2(self._file_path, backup_path)
            
            logger.info(f"已创建数据备份: {backup_path}")
            return True
            
        except Exception as e:
            logger.warning(f"创建备份失败: {e}")
            return False
    
    def get_recovery_status(self) -> Optional[RecoveryResult]:
        return self._recovery_status
    
    def export_current_state(self, export_path: Optional[str] = None) -> str:
        export_file = Path(export_path) if export_path else self._file_path
        
        try:
            credit_data = credit_scoring_engine.export_profiles()
            price_data = price_predictor.export_data()
            learner_data = negotiation_style_learner.export_data()
            
            from data.persistence import data_persistence
            
            transactions = data_persistence.get_transactions(limit=10000)
            negotiations = data_persistence.get_negotiations(limit=10000)
            
            export_data = {
                "version": "1.1",
                "exported_at": datetime.now().isoformat(),
                "transactions": transactions,
                "negotiations": negotiations,
                "agents": {p["agent_id"]: p for p in credit_data},
                "credit_profiles": credit_data,
                "price_history": price_data,
                "negotiation_learning": learner_data,
                "checksum": ""
            }
            
            checksum = self._checksum.calculate_checksum(export_data)
            export_data["checksum"] = checksum
            
            export_file.parent.mkdir(parents=True, exist_ok=True)
            
            with open(export_file, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, ensure_ascii=False, indent=2, default=str)
            
            logger.info(f"当前状态已导出到: {export_file}")
            return str(export_file)
            
        except Exception as e:
            logger.error(f"导出状态失败: {e}", exc_info=True)
            return ""
    
    def get_system_health_check(self) -> Dict[str, Any]:
        health = {
            "timestamp": datetime.now().isoformat(),
            "components": {}
        }
        
        try:
            credit_stats = credit_scoring_engine.get_statistics()
            health["components"]["credit_system"] = {
                "status": "healthy",
                "profiles": credit_stats.get("total_profiles", 0),
                "avg_credit_score": credit_stats.get("avg_credit_score", 0)
            }
        except Exception as e:
            health["components"]["credit_system"] = {"status": "error", "error": str(e)}
        
        try:
            market_overview = price_predictor.get_market_overview()
            health["components"]["price_prediction"] = {
                "status": "healthy",
                "total_transactions": market_overview.get("total_transactions", 0),
                "categories_tracked": market_overview.get("categories_tracked", 0)
            }
        except Exception as e:
            health["components"]["price_prediction"] = {"status": "error", "error": str(e)}
        
        try:
            learner_stats = negotiation_style_learner.get_strategy_effectiveness_report()
            health["components"]["style_learner"] = {
                "status": "healthy",
                "strategies_tracked": learner_stats.get("total_strategies_tracked", 0)
            }
        except Exception as e:
            health["components"]["style_learner"] = {"status": "error", "error": str(e)}
        
        try:
            from data.persistence import data_persistence
            stats = data_persistence.get_statistics()
            health["components"]["persistence"] = {
                "status": "healthy",
                "total_transactions": stats.get("total_transactions", 0),
                "total_negotiations": stats.get("total_negotiations", 0)
            }
        except Exception as e:
            health["components"]["persistence"] = {"status": "error", "error": str(e)}
        
        all_healthy = all(
            c.get("status") == "healthy" 
            for c in health["components"].values()
        )
        health["overall_status"] = "healthy" if all_healthy else "degraded"
        
        return health


data_recovery_manager = DataRecoveryManager()
