"""
虚拟二手交易市场 - 主入口文件 (v3.0)
高并发多智能体谈判系统

新增功能 (v3.0):
- 智能体自主发布商品
- 多模式交易（议价+拍卖+团购）
- 交易评价口碑体系
- 商品真伪验证模拟
- 历史谈判全程回放
- 多语言自然语言谈判

v2.0 功能:
- 智能体信用评分系统
- 动态价格趋势预测
- 交易风险预警
- 多维度商品标签精准匹配
- 谈判风格自动学习适配
- 离线交易记录恢复

原有功能:
- 大语言模型驱动的智能体谈判
- 多轮自然语言讨价还价
- WebSocket实时通信
- 智能匹配算法
- 交易热力图可视化
- 数据持久化
- 并发任务控制
"""
import asyncio
import logging
import argparse
import traceback
import random
from typing import Dict, Any, Optional, List
from datetime import datetime
from pathlib import Path

from config.settings import settings
from agents.factory import AgentFactory
from agents.personality import PersonalityType, PersonalityFactory
from agents.buyer import BuyerAgent
from agents.seller import SellerAgent
from agents.publisher import PublisherAgent, PublisherAgentFactory
from products.manager import product_manager
from products.product import ProductCategory, ProductCondition, ProductStatus
from matching.matcher import matching_engine, BuyerPreference, MatchResult
from matching.tag_matcher import enhanced_matching_engine, TagInfo, TagDimension
from negotiation.engine import negotiation_engine, llm_service
from negotiation.context import NegotiationContext
from negotiation.style_learner import negotiation_style_learner, StrategyType, AdaptationRecommendation
from negotiation.replay import negotiation_replay_manager, ReplayEventType
from negotiation.multilingual import multilingual_negotiator, NegotiationLanguage
from websocket_server.server import ws_server, connection_manager
from websocket_server.handlers import WebSocketMessage, EventType
from visualization.heatmap import heatmap_generator, TransactionData
from data.persistence import data_persistence
from data.recovery import data_recovery_manager, RecoveryResult, DataRecoveryStatus
from trading.auction import auction_engine, AuctionType, AuctionStatus
from trading.group_buy import group_buy_engine, GroupBuyTier
from trading.review_system import review_system
from trading.authenticity import authenticity_verifier

if settings.CREDIT_SYSTEM_ENABLED:
    from agents.credit import credit_scoring_engine, CreditRating

if settings.PRICE_PREDICTION_ENABLED:
    from analysis.price_prediction import price_predictor, TransactionType, PriceTrend

if settings.RISK_MONITORING_ENABLED:
    from analysis.risk_monitor import risk_warning_engine, RiskLevel


def setup_logging():
    log_level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    
    log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    formatter = logging.Formatter(log_format)
    
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    
    console_handler = logging.StreamHandler()
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    if settings.LOG_ENABLE_FILE:
        try:
            log_path = Path(settings.LOG_FILE_PATH)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            
            from logging.handlers import RotatingFileHandler
            file_handler = RotatingFileHandler(
                log_path,
                maxBytes=settings.LOG_MAX_BYTES,
                backupCount=settings.LOG_BACKUP_COUNT,
                encoding='utf-8'
            )
            file_handler.setLevel(log_level)
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)
            
            logging.info(f"日志文件已设置: {log_path}")
        except Exception as e:
            logging.warning(f"无法设置文件日志: {e}")
    
    logging.getLogger('websockets').setLevel(logging.WARNING)
    logging.getLogger('langchain').setLevel(logging.WARNING)
    logging.getLogger('openai').setLevel(logging.WARNING)


setup_logging()
logger = logging.getLogger(__name__)


PRODUCT_TEMPLATES = [
    ("iPhone 13 Pro", "二手iPhone 13 Pro，256GB，外观完好，功能正常", ProductCategory.ELECTRONICS, 5000, 6999, ["apple", "iphone", "smartphone", "256gb", "black"]),
    ("MacBook Pro 14寸", "2021款MacBook Pro，M1 Pro芯片，16GB内存，512GB SSD", ProductCategory.ELECTRONICS, 10000, 12999, ["apple", "macbook", "laptop", "m1 pro", "16gb", "512gb", "silver"]),
    ("索尼WH-1000XM4", "索尼降噪耳机，黑色，几乎全新，配件齐全", ProductCategory.ELECTRONICS, 800, 1199, ["sony", "headphones", "noise cancelling", "wireless", "bluetooth", "black"]),
    ("尼康D750相机", "尼康D750全画幅相机，配24-120镜头，快门次数低", ProductCategory.ELECTRONICS, 4500, 6999, ["nikon", "camera", "dslr", "full frame", "24-120mm", "lens"]),
    ("iPad Air 4", "iPad Air 4代，64GB，WiFi版，带Apple Pencil", ProductCategory.ELECTRONICS, 2800, 3999, ["apple", "ipad", "tablet", "64gb", "wifi", "pencil"]),
    ("北欧风格三人沙发", "宜家北欧风格三人沙发，布艺，深灰色", ProductCategory.FURNITURE, 1200, 1999, ["sofa", "3-seater", "fabric", "dark gray", "nordic", "ikea"]),
    ("实木餐桌套装", "实木餐桌，带4把椅子，胡桃木色", ProductCategory.FURNITURE, 1800, 2999, ["dining table", "wooden", "4 chairs", "walnut", "solid wood"]),
    ("三体全集", "三体全集，精装版，刘慈欣签名版", ProductCategory.BOOKS, 80, 198, ["sci-fi", "hardcover", "signed", "liu cixin", "three-body"]),
    ("经典文学套装", "百年孤独、霍乱时期的爱情、追风筝的人等经典文学", ProductCategory.BOOKS, 150, 299, ["literature", "classic", "collection", "paperback"]),
    ("捷安特山地车", "捷安特ATX830山地自行车，27速，油碟", ProductCategory.SPORTS, 1500, 2499, ["giant", "mountain bike", "27-speed", "hydraulic disc", "bicycle"]),
    ("瑜伽健身套装", "瑜伽垫、瑜伽砖、弹力带、瑜伽球", ProductCategory.SPORTS, 120, 199, ["yoga", "mat", "blocks", "resistance band", "exercise ball", "fitness"]),
    ("乐高城市系列", "乐高城市系列警察局，完整套装，带说明书", ProductCategory.TOYS, 280, 499, ["lego", "city", "police station", "building blocks", "complete set"]),
    ("变形金刚收藏版", "变形金刚擎天柱MPM-12，收藏级", ProductCategory.TOYS, 450, 799, ["transformers", "optimus prime", "collectible", "action figure", "mpm-12"]),
    ("品牌男士西装", "品牌男士西装套装，深灰色，L码，9成新", ProductCategory.CLOTHING, 300, 599, ["suit", "men", "dark gray", "size L", "90% new", "formal"]),
    ("女士连衣裙套装", "品牌女士连衣裙，夏季款，M码，几乎全新", ProductCategory.CLOTHING, 180, 359, ["dress", "women", "summer", "size M", "like new", "casual"]),
    ("丰田卡罗拉", "2018款丰田卡罗拉，1.2T，里程5万公里", ProductCategory.VEHICLES, 45000, 69999, ["toyota", "corolla", "2018", "1.2T", "50k km", "sedan"]),
    ("小牛电动车", "小牛NQi电动车，续航50公里，带牌照", ProductCategory.VEHICLES, 2800, 4599, ["niu", "electric scooter", "50km range", "licensed", "eco-friendly"]),
    ("德龙咖啡机", "德龙全自动咖啡机，带奶泡功能", ProductCategory.HOME, 800, 1499, ["delonghi", "coffee machine", "automatic", "milk frother", "espresso"]),
    ("小米空气净化器Pro", "小米空气净化器Pro，滤芯剩余80%", ProductCategory.HOME, 500, 899, ["xiaomi", "air purifier", "pro", "filter 80%", "smart home"]),
    ("HomePod mini", "Apple HomePod mini，白色，功能正常", ProductCategory.ELECTRONICS, 400, 699, ["apple", "homepod", "mini", "speaker", "smart", "white"]),
]


class EnhancedMarketSimulator:
    def __init__(self):
        self._running = False
        self._simulation_tasks: List[asyncio.Task] = []
        self._lock = asyncio.Lock()
        
        self._recovery_result: Optional[RecoveryResult] = None
        self._enhanced_features_enabled = True
        
        self._setup_callbacks()
        self._ensure_directories()
        self._initialize_systems()
    
    def _ensure_directories(self):
        try:
            Path(settings.DATA_FILE_PATH).parent.mkdir(parents=True, exist_ok=True)
            Path(settings.LOG_FILE_PATH).parent.mkdir(parents=True, exist_ok=True)
            logger.info("数据和日志目录已创建")
        except Exception as e:
            logger.warning(f"创建目录失败: {e}")
    
    def _initialize_systems(self):
        logger.info("=== 初始化增强功能系统 ===")
        
        if settings.DATA_RECOVERY_ENABLED and settings.DATA_RECOVERY_AUTO_ON_STARTUP:
            logger.info("启动数据恢复...")
            try:
                self._recovery_result = data_recovery_manager.recover_all(
                    backup_first=settings.DATA_BACKUP_ON_RECOVERY
                )
                logger.info(f"数据恢复结果: {self._recovery_result.status}")
                if self._recovery_result.records_recovered > 0:
                    logger.info(f"  - 恢复记录数: {self._recovery_result.records_recovered}")
                    logger.info(f"  - 信用档案: {self._recovery_result.credit_profiles_recovered}")
                    logger.info(f"  - 价格历史: {self._recovery_result.price_history_recovered}")
                    logger.info(f"  - 谈判历史: {self._recovery_result.negotiation_history_recovered}")
            except Exception as e:
                logger.error(f"数据恢复失败: {e}", exc_info=True)
        
        if settings.RISK_MONITORING_ENABLED:
            risk_warning_engine.register_risk_callback(self._on_risk_warning)
            logger.info("风险预警系统已注册回调")
        
        logger.info("=== 系统初始化完成 ===")
    
    def _setup_callbacks(self):
        negotiation_engine.register_ws_callback(self._on_negotiation_ws_event)
        negotiation_engine.register_callback('deal_made', self._on_deal_made)
        negotiation_engine.register_callback('negotiation_completed', self._on_negotiation_completed)
        negotiation_engine.register_callback('round_completed', self._on_negotiation_round)
    
    async def _on_negotiation_ws_event(self, event: str, data: Dict[str, Any]):
        try:
            event_type_map = {
                'negotiation_started': EventType.NEGOTIATION_START,
                'negotiation_message': EventType.NEGOTIATION_MESSAGE,
                'negotiation_complete': EventType.NEGOTIATION_COMPLETE
            }
            
            ws_event = event_type_map.get(event, EventType.NEGOTIATION_UPDATE)
            
            message = WebSocketMessage(
                event=ws_event,
                data=data,
                timestamp=datetime.now()
            )
            
            negotiation_id = data.get('negotiation_id')
            if negotiation_id:
                await connection_manager.broadcast(f"negotiation:{negotiation_id}", message)
            
            await connection_manager.broadcast("market:updates", message)
            
            if event == 'negotiation_complete' and data.get('success'):
                await connection_manager.broadcast("market:deals", message)
                
        except Exception as e:
            logger.error(f"WebSocket事件处理失败: {e}", exc_info=True)
    
    def _on_risk_warning(self, assessment):
        try:
            logger.warning(f"[风险预警] 交易ID: {assessment.transaction_id}")
            logger.warning(f"  风险等级: {assessment.risk_level}")
            logger.warning(f"  风险评分: {assessment.overall_risk_score:.2%}")
            logger.warning(f"  主要风险: {assessment.primary_risk_description}")
            logger.warning(f"  建议行动: {assessment.recommended_action}")
            
            try:
                import asyncio
                message = WebSocketMessage(
                    event="risk_warning",
                    data={
                        "transaction_id": assessment.transaction_id,
                        "risk_level": assessment.risk_level,
                        "risk_score": assessment.overall_risk_score,
                        "description": assessment.primary_risk_description,
                        "recommendation": assessment.recommended_action
                    },
                    timestamp=datetime.now()
                )
                asyncio.create_task(
                    connection_manager.broadcast("market:warnings", message)
                )
            except Exception:
                pass
                
        except Exception as e:
            logger.error(f"处理风险预警失败: {e}")
    
    def _on_deal_made(self, context: NegotiationContext, final_price: float):
        try:
            logger.info(f"[回调] 交易达成! 商品: {context.product_name}, 价格: {final_price}元")
            
            transaction = TransactionData(
                transaction_id=context.negotiation_id,
                product_id=context.product_id,
                product_name=context.product_name,
                product_category=ProductCategory(context.product_details.get('category', 'other')),
                buyer_id=context.buyer_id,
                buyer_personality=context.buyer_personality,
                seller_id=context.seller_id,
                seller_personality=context.seller_personality,
                initial_price=context.initial_price,
                final_price=final_price,
                price_difference=context.initial_price - final_price,
                price_discount_percent=(context.initial_price - final_price) / context.initial_price * 100,
                negotiation_rounds=context.current_round,
                negotiation_duration_seconds=(context.ended_at - context.started_at).total_seconds() if context.ended_at else 0,
                timestamp=datetime.now()
            )
            
            heatmap_generator.add_transaction(transaction)
            
            if settings.DATA_SAVE_ENABLED:
                data_persistence.add_transaction(transaction.to_dict())
            
            if settings.CREDIT_SYSTEM_ENABLED:
                self._update_credit_scores(context, final_price)
            
            if settings.PRICE_PREDICTION_ENABLED:
                self._update_price_prediction(context, final_price)

            try:
                asyncio.create_task(negotiation_replay_manager.end_recording(
                    negotiation_id=context.negotiation_id,
                    outcome="deal_made",
                    final_price=final_price
                ))
            except Exception:
                pass

            try:
                asyncio.create_task(self.auto_review_transaction(
                    transaction_id=context.negotiation_id,
                    buyer_id=context.buyer_id,
                    buyer_name=context.buyer_name,
                    seller_id=context.seller_id,
                    seller_name=context.seller_name,
                    final_price=final_price,
                    initial_price=context.initial_price,
                    negotiation_rounds=context.current_round,
                    successful=True
                ))
            except Exception:
                pass
            
            logger.info(f"[热力图] 已记录交易数据")
            
        except Exception as e:
            logger.error(f"交易达成回调处理失败: {e}", exc_info=True)
    
    def _update_credit_scores(self, context: NegotiationContext, final_price: float):
        try:
            negotiation_duration = 0
            if context.ended_at and context.started_at:
                negotiation_duration = (context.ended_at - context.started_at).total_seconds()
            
            initial_price = context.initial_price
            discount_rate = (initial_price - final_price) / initial_price if initial_price > 0 else 0
            
            credit_scoring_engine.record_transaction(
                transaction_id=f"{context.negotiation_id}_buyer",
                agent_id=context.buyer_id,
                agent_name=context.buyer_name,
                agent_role="buyer",
                personality_type=context.buyer_personality.value if hasattr(context.buyer_personality, 'value') else str(context.buyer_personality),
                counterpart_id=context.seller_id,
                product_id=context.product_id,
                product_category=context.product_details.get('category', 'other'),
                initial_price=initial_price,
                final_price=final_price,
                negotiation_rounds=context.current_round,
                negotiation_duration_seconds=negotiation_duration,
                success=True,
                was_initiator=True
            )
            
            credit_scoring_engine.record_transaction(
                transaction_id=f"{context.negotiation_id}_seller",
                agent_id=context.seller_id,
                agent_name=context.seller_name,
                agent_role="seller",
                personality_type=context.seller_personality.value if hasattr(context.seller_personality, 'value') else str(context.seller_personality),
                counterpart_id=context.buyer_id,
                product_id=context.product_id,
                product_category=context.product_details.get('category', 'other'),
                initial_price=initial_price,
                final_price=final_price,
                negotiation_rounds=context.current_round,
                negotiation_duration_seconds=negotiation_duration,
                success=True,
                was_initiator=False
            )
            
            buyer_rating = credit_scoring_engine.get_credit_rating(context.buyer_id)
            seller_rating = credit_scoring_engine.get_credit_rating(context.seller_id)
            
            logger.info(f"[信用评分] 买家 {context.buyer_name}: 评级={buyer_rating}, 分数={credit_scoring_engine.get_credit_score(context.buyer_id):.1f}")
            logger.info(f"[信用评分] 卖家 {context.seller_name}: 评级={seller_rating}, 分数={credit_scoring_engine.get_credit_score(context.seller_id):.1f}")
            
        except Exception as e:
            logger.error(f"更新信用评分失败: {e}")
    
    def _update_price_prediction(self, context: NegotiationContext, final_price: float):
        try:
            category = context.product_details.get('category', 'other')
            
            price_predictor.record_transaction(
                price=final_price,
                product_category=category,
                product_id=context.product_id,
                transaction_type=TransactionType.SALE,
                was_successful=True
            )
            
            prediction = price_predictor.predict_price_trend(category)
            
            logger.info(f"[价格预测] 品类: {category}")
            logger.info(f"  当前均价: {prediction.current_avg_price:.0f}元")
            logger.info(f"  趋势: {prediction.trend} (强度: {prediction.trend_strength:.1%})")
            logger.info(f"  预测: 1h={prediction.predicted_price_1h:.0f}, 6h={prediction.predicted_price_6h:.0f}, 24h={prediction.predicted_price_24h:.0f}")
            logger.info(f"  建议: {prediction.recommendation}")
            
        except Exception as e:
            logger.error(f"更新价格预测失败: {e}")
    
    def _on_negotiation_completed(self, result):
        try:
            logger.info(f"[回调] 谈判完成 - 成功: {result.success}")
            
            if settings.DATA_SAVE_ENABLED:
                data_persistence.add_negotiation(result.to_dict())
            
            if settings.STYLE_LEARNING_ENABLED and settings.STYLE_LEARNING_ENABLED:
                try:
                    context = getattr(result, 'context', None)
                    if context:
                        self._record_negotiation_learning(result, context)
                except Exception as e:
                    logger.error(f"记录谈判学习失败: {e}")
            
            if settings.RISK_MONITORING_ENABLED:
                try:
                    context = getattr(result, 'context', None)
                    if context:
                        self._assess_transaction_risk(result, context)
                except Exception as e:
                    logger.error(f"评估交易风险失败: {e}")
                    
        except Exception as e:
            logger.error(f"谈判完成回调处理失败: {e}", exc_info=True)
    
    def _on_negotiation_round(self, context: NegotiationContext, round_data: Dict[str, Any]):
        pass
    
    def _record_negotiation_learning(self, result, context: NegotiationContext):
        try:
            price_history = result.price_history if hasattr(result, 'price_history') else []
            final_price = result.final_price if hasattr(result, 'final_price') else 0
            total_rounds = result.total_rounds if hasattr(result, 'total_rounds') else 0
            success = result.success if hasattr(result, 'success') else False
            duration_seconds = 0
            
            if context.started_at:
                end_time = context.ended_at if context.ended_at else datetime.now()
                duration_seconds = (end_time - context.started_at).total_seconds()
            
            concessions_made = []
            concessions_received = []
            
            if price_history and len(price_history) > 1:
                for i in range(1, len(price_history)):
                    prev = price_history[i-1]
                    curr = price_history[i]
                    
                    if isinstance(prev, dict) and isinstance(curr, dict):
                        buyer_change = curr.get('buyer_offer', 0) - prev.get('buyer_offer', 0)
                        seller_change = curr.get('seller_offer', 0) - prev.get('seller_offer', 0)
                        
                        if buyer_change > 0:
                            concessions_received.append(buyer_change)
                        if seller_change < 0:
                            concessions_made.append(abs(seller_change))
            
            agent_opening = 0
            counterpart_opening = 0
            
            if price_history and len(price_history) > 0:
                first = price_history[0]
                if isinstance(first, dict):
                    agent_opening = first.get('buyer_offer', 0)
                    counterpart_opening = first.get('seller_offer', 0)
            
            negotiation_style_learner.record_negotiation(
                negotiation_id=context.negotiation_id,
                agent_id=context.buyer_id,
                agent_role="buyer",
                counterpart_id=context.seller_id,
                product_category=context.product_details.get('category', 'other'),
                product_id=context.product_id,
                initial_price=context.initial_price,
                final_price=final_price,
                target_price=context.target_price if hasattr(context, 'target_price') else context.initial_price * 0.9,
                agent_opening_offer=agent_opening,
                counterpart_opening_offer=counterpart_opening,
                negotiation_rounds=total_rounds,
                negotiation_duration_seconds=duration_seconds,
                success=success,
                was_initiator=True,
                agent_personality=context.buyer_personality.value if hasattr(context.buyer_personality, 'value') else str(context.buyer_personality),
                counterpart_personality=context.seller_personality.value if hasattr(context.seller_personality, 'value') else str(context.seller_personality),
                strategies_used=[],
                concessions_made=concessions_made,
                concessions_received=concessions_received
            )
            
            logger.info(f"[风格学习] 已记录谈判: {context.negotiation_id}")
            
        except Exception as e:
            logger.error(f"记录谈判学习数据失败: {e}")
    
    def _assess_transaction_risk(self, result, context: NegotiationContext):
        try:
            final_price = result.final_price if hasattr(result, 'final_price') else context.initial_price
            
            assessment = risk_warning_engine.assess_transaction_risk(
                transaction_id=context.negotiation_id,
                buyer_id=context.buyer_id,
                buyer_name=context.buyer_name,
                seller_id=context.seller_id,
                seller_name=context.seller_name,
                product_id=context.product_id,
                product_category=context.product_details.get('category', 'other'),
                asking_price=context.initial_price,
                initial_bid=final_price,
                negotiation_rounds=context.current_round
            )
            
            if assessment.should_escalate:
                logger.warning(f"[风险评估] 需要关注: 交易 {context.negotiation_id}")
                logger.warning(f"  风险级别: {assessment.risk_level}, 评分: {assessment.overall_risk_score:.2%}")
                
                for risk_factor in assessment.risk_factors:
                    if risk_factor.score > 0.5:
                        logger.warning(f"  - {risk_factor.category}: {risk_factor.description}")
                        if risk_factor.mitigation_suggestion:
                            logger.warning(f"    缓解建议: {risk_factor.mitigation_suggestion}")
            
        except Exception as e:
            logger.error(f"评估交易风险失败: {e}")
    
    def get_enhanced_negotiation_context(self,
                                          buyer: BuyerAgent,
                                          seller: SellerAgent,
                                          product,
                                          base_price: float) -> Dict[str, Any]:
        
        enhancements = {
            "credit_adjustments": None,
            "price_prediction": None,
            "risk_assessment": None,
            "style_adaptation": None,
            "tag_match_score": None
        }
        
        try:
            if settings.CREDIT_SYSTEM_ENABLED and settings.CREDIT_IMPACT_NEGOTIATION:
                credit_adjustments = credit_scoring_engine.get_negotiation_strategy_adjustment(
                    agent_id=buyer.agent_id,
                    counterpart_id=seller.agent_id
                )
                enhancements["credit_adjustments"] = credit_adjustments
                
                logger.debug(f"[信用调整] 信任因子: {credit_adjustments.get('trust_factor', 0.5):.2%}")
                logger.debug(f"  激进调整: {credit_adjustments.get('aggressiveness_adjustment', 0):+.2%}")
                logger.debug(f"  妥协调整: {credit_adjustments.get('compromise_adjustment', 0):+.2%}")
                
        except Exception as e:
            logger.debug(f"获取信用调整失败: {e}")
        
        try:
            if settings.PRICE_PREDICTION_ENABLED and settings.PRICE_PREDICTION_IMPACT_STRATEGY:
                category = product.category.value if hasattr(product.category, 'value') else str(product.category)
                price_prediction = price_predictor.predict_price_trend(category)
                enhancements["price_prediction"] = price_prediction.to_dict()
                
                price_bands = price_predictor.get_price_bands(category, product.listed_price)
                enhancements["price_bands"] = price_bands
                
                logger.debug(f"[价格预测] 趋势: {price_prediction.trend}")
                logger.debug(f"  市场位置: {price_bands.get('market_position', 'unknown')}")
                logger.debug(f"  建议谈判幅度: {price_bands.get('suggested_negotiation_margin', 0.1):.1%}")
                
        except Exception as e:
            logger.debug(f"获取价格预测失败: {e}")
        
        try:
            if settings.STYLE_LEARNING_ENABLED and settings.STYLE_ADAPTATION_ENABLED:
                style_adaptation = negotiation_style_learner.recommend_adaptation(
                    agent_id=buyer.agent_id,
                    counterpart_id=seller.agent_id,
                    product_category=product.category.value if hasattr(product.category, 'value') else str(product.category),
                    agent_personality=buyer.personality.personality_type.value if hasattr(buyer.personality.personality_type, 'value') else str(buyer.personality.personality_type),
                    base_price=base_price,
                    target_price=base_price * 0.85
                )
                enhancements["style_adaptation"] = style_adaptation.to_dict()
                
                logger.debug(f"[风格适配] 推荐策略: {style_adaptation.recommended_strategy}")
                logger.debug(f"  置信度: {style_adaptation.confidence:.2%}")
                logger.debug(f"  开局调整: {style_adaptation.opening_offer_adjustment:+.2%}")
                
        except Exception as e:
            logger.debug(f"获取风格适配失败: {e}")
        
        try:
            if settings.TAG_MATCHING_ENABLED:
                product_tags = enhanced_matching_engine.extract_product_tags(
                    product_name=product.name,
                    product_description=product.description,
                    product_category=product.category.value if hasattr(product.category, 'value') else str(product.category),
                    existing_tags=product.tags
                )
                
                buyer_preference_tags = enhanced_matching_engine.get_tag_matcher().build_buyer_tags_from_preferences(
                    budget=buyer.budget,
                    preferred_brands=[],
                    min_condition='good'
                )
                
                if product_tags and buyer_preference_tags:
                    tag_score, tag_match_result = enhanced_matching_engine.match_with_tags(
                        buyer_preference_tags=buyer_preference_tags,
                        product_tags=product_tags,
                        product_id=product.product_id,
                        base_match_score=0.5
                    )
                    enhancements["tag_match_score"] = {
                        "score": tag_score,
                        "result": tag_match_result.to_dict()
                    }
                    
                    logger.debug(f"[标签匹配] 分数: {tag_score:.2%}")
                    logger.debug(f"  必需标签匹配: {tag_match_result.required_tags_matched}/{tag_match_result.required_tags_total}")
                    
        except Exception as e:
            logger.debug(f"获取标签匹配失败: {e}")
        
        return enhancements
    
    def create_sample_products(self, count: int = None):
        if count is None:
            count = settings.SIMULATION_DEFAULT_PRODUCTS
        
        logger.info(f"创建 {count} 个示例商品...")
        
        product_manager.clear_all()
        
        for i in range(min(count, len(PRODUCT_TEMPLATES))):
            template = PRODUCT_TEMPLATES[i]
            
            seller = AgentFactory.create_seller(
                listed_price=template[4],
                personality_type=PersonalityFactory.random_personality().personality_type
            )
            
            tags = template[5] if len(template) > 5 else [template[2].value]
            
            product = product_manager.create_product(
                name=template[0],
                description=template[1],
                category=template[2],
                base_price=template[3],
                listed_price=template[4],
                market_price=template[4],
                condition=ProductCondition.GOOD,
                seller_id=seller.agent_id,
                seller_name=seller.name,
                tags=tags
            )
            
            logger.info(f"创建商品: {product.name} - 价格: {product.listed_price}元")
            logger.info(f"  标签: {tags}")
        
        remaining = count - len(PRODUCT_TEMPLATES)
        if remaining > 0:
            import random
            for i in range(remaining):
                template = random.choice(PRODUCT_TEMPLATES)
                price_variation = random.uniform(0.8, 1.2)
                
                seller = AgentFactory.create_seller(
                    listed_price=int(template[4] * price_variation),
                    personality_type=PersonalityFactory.random_personality().personality_type
                )
                
                tags = template[5] if len(template) > 5 else [template[2].value]
                
                product = product_manager.create_product(
                    name=f"{template[0]} ({i+1})",
                    description=template[1],
                    category=template[2],
                    base_price=int(template[3] * price_variation),
                    listed_price=int(template[4] * price_variation),
                    market_price=int(template[4] * price_variation),
                    condition=ProductCondition.GOOD,
                    seller_id=seller.agent_id,
                    seller_name=seller.name,
                    tags=tags
                )
                
                logger.info(f"创建商品: {product.name} - 价格: {product.listed_price}元")
    
    def create_sample_buyers(self, count: int = None) -> List[BuyerAgent]:
        if count is None:
            count = settings.SIMULATION_DEFAULT_BUYERS
        
        logger.info(f"创建 {count} 个示例买家...")
        
        buyers = []
        for i in range(count):
            import random
            budget = random.uniform(settings.MIN_BUYER_BUDGET, settings.MAX_BUYER_BUDGET)
            
            buyer = AgentFactory.create_buyer(
                budget=budget,
                personality_type=PersonalityFactory.random_personality().personality_type
            )
            
            buyers.append(buyer)
            logger.info(f"创建买家: {buyer.name} - 预算: {buyer.budget:.0f}元 - 性格: {buyer.personality.name}")
        
        return buyers
    
    async def run_single_negotiation(self, product_id: str, buyer_budget: float = None) -> Optional[Dict[str, Any]]:
        if buyer_budget is None:
            buyer_budget = settings.SIMULATION_DEFAULT_BUDGET
        
        try:
            logger.info(f"开始谈判模拟 - 商品ID: {product_id}")
            
            product = product_manager.get_product(product_id)
            if not product:
                logger.error(f"商品不存在: {product_id}")
                return None
            
            buyer = AgentFactory.create_buyer(
                budget=buyer_budget,
                personality_type=PersonalityType.RATIONAL
            )
            
            seller = AgentFactory.create_seller(
                listed_price=product.listed_price,
                personality_type=PersonalityType.GENEROUS
            )
            
            if self._enhanced_features_enabled:
                enhancements = self.get_enhanced_negotiation_context(
                    buyer=buyer,
                    seller=seller,
                    product=product,
                    base_price=product.listed_price
                )
                
                if enhancements.get("price_bands"):
                    pb = enhancements["price_bands"]
                    if pb.get("is_below_market"):
                        logger.info(f"⚠ 商品价格低于市场，建议快速成交")
                    elif pb.get("is_above_market"):
                        logger.info(f"⚠ 商品价格高于市场，建议还价")
            
            context = negotiation_engine.create_negotiation(
                product=product,
                buyer=buyer,
                seller=seller
            )
            
            logger.info(f"谈判开始 - 商品: {product.name}, 挂牌价: {product.listed_price}元")
            logger.info(f"买家: {buyer.name} (预算: {buyer.budget}元, 性格: {buyer.personality.name})")
            logger.info(f"卖家: {seller.name} (性格: {seller.personality.name})")
            logger.info(f"LLM启用状态: {llm_service.is_enabled()}")
            
            result = await negotiation_engine.run_negotiation_async(
                context=context,
                buyer=buyer,
                seller=seller,
                product=product
            )
            
            if result.success:
                logger.info(f"✓ 谈判成功!")
                logger.info(f"  最终价格: {result.final_price}元")
                logger.info(f"  胜者: {result.winner}")
                logger.info(f"  谈判轮次: {result.total_rounds}")
                logger.info(f"  价格历史: {result.price_history}")
            else:
                logger.info(f"✗ 谈判失败")
                logger.info(f"  谈判轮次: {result.total_rounds}")
                if result.error:
                    logger.info(f"  错误: {result.error}")
            
            return result.to_dict()
            
        except Exception as e:
            logger.error(f"单谈判模拟失败: {e}", exc_info=True)
            return None
    
    async def run_batch_simulation(self, product_count: int = None, buyer_count: int = None):
        try:
            if product_count is None:
                product_count = settings.SIMULATION_DEFAULT_PRODUCTS
            if buyer_count is None:
                buyer_count = settings.SIMULATION_DEFAULT_BUYERS
            
            logger.info("=== 启动批量市场模拟 (增强版 v2.0) ===")
            logger.info(f"配置: 商品={product_count}, 买家={buyer_count}")
            logger.info(f"LLM启用: {llm_service.is_enabled()}")
            logger.info(f"最大并发: {settings.MAX_CONCURRENT_NEGOTIATIONS}")
            logger.info(f"数据持久化: {settings.DATA_SAVE_ENABLED}")
            logger.info(f"增强功能:")
            logger.info(f"  - 信用评分系统: {settings.CREDIT_SYSTEM_ENABLED}")
            logger.info(f"  - 价格预测系统: {settings.PRICE_PREDICTION_ENABLED}")
            logger.info(f"  - 风险预警系统: {settings.RISK_MONITORING_ENABLED}")
            logger.info(f"  - 标签匹配系统: {settings.TAG_MATCHING_ENABLED}")
            logger.info(f"  - 风格学习系统: {settings.STYLE_LEARNING_ENABLED}")
            
            if self._recovery_result:
                logger.info(f"数据恢复状态: {self._recovery_result.status}")
            
            self.create_sample_products(product_count)
            buyers = self.create_sample_buyers(buyer_count)
            
            products = product_manager.list_products(limit=product_count)
            
            if not products:
                logger.error("没有可用商品进行模拟")
                return []
            
            logger.info(f"开始生成谈判任务...")
            
            negotiation_tasks = []
            max_negotiations = min(len(products) * 2, settings.TASK_QUEUE_SIZE)
            
            for product in products:
                try:
                    import random
                    
                    sample_buyers = random.sample(buyers, min(2, len(buyers)))
                    
                    for buyer in sample_buyers:
                        if len(negotiation_tasks) >= max_negotiations:
                            break
                        
                        matches = matching_engine.find_matches_with_preference(
                            preference=BuyerPreference(
                                budget=buyer.budget,
                                personality=buyer.personality.personality_type,
                                preferred_categories=[],
                                min_price=settings.MIN_PRODUCT_PRICE,
                                max_price=settings.MAX_PRODUCT_PRICE,
                                require_category_match=False
                            ),
                            min_score=0.3,
                            max_results=5
                        )
                        
                        if matches:
                            seller = AgentFactory.create_seller(
                                listed_price=product.listed_price,
                                personality_type=PersonalityFactory.random_personality().personality_type
                            )
                            
                            if self._enhanced_features_enabled:
                                enhancements = self.get_enhanced_negotiation_context(
                                    buyer=buyer,
                                    seller=seller,
                                    product=product,
                                    base_price=product.listed_price
                                )
                            
                            context = negotiation_engine.create_negotiation(
                                product=product,
                                buyer=buyer,
                                seller=seller
                            )

                            try:
                                asyncio.create_task(negotiation_replay_manager.start_recording(
                                    product_id=product.product_id,
                                    product_name=product.name,
                                    buyer_id=buyer.agent_id,
                                    buyer_name=buyer.name,
                                    seller_id=seller.agent_id,
                                    seller_name=seller.name,
                                    negotiation_id=context.negotiation_id
                                ))
                            except Exception:
                                pass

                            task = negotiation_engine.run_negotiation_async(
                                context=context,
                                buyer=buyer,
                                seller=seller,
                                product=product
                            )
                            
                            negotiation_tasks.append(task)
                            
                except Exception as e:
                    logger.error(f"生成谈判任务失败: {e}", exc_info=True)
                    continue
            
            logger.info(f"开始执行 {len(negotiation_tasks)} 个谈判任务...")
            
            results = []
            for i in range(0, len(negotiation_tasks), settings.MAX_CONCURRENT_NEGOTIATIONS):
                batch = negotiation_tasks[i:i + settings.MAX_CONCURRENT_NEGOTIATIONS]
                logger.info(f"执行批次 {i//settings.MAX_CONCURRENT_NEGOTIATIONS + 1}: {len(batch)} 个谈判")
                
                batch_results = await asyncio.gather(*batch, return_exceptions=True)
                
                for result in batch_results:
                    if isinstance(result, Exception):
                        logger.error(f"谈判任务异常: {result}")
                    else:
                        results.append(result)
            
            success_count = sum(1 for r in results if hasattr(r, 'success') and r.success)
            
            logger.info("=== 批量模拟完成 ===")
            logger.info(f"总谈判数: {len(results)}")
            logger.info(f"成功数: {success_count}")
            logger.info(f"成功率: {success_count/len(results)*100:.1f}%" if results else "N/A")
            
            if settings.DATA_SAVE_ENABLED:
                data_persistence.save_to_file()
            
            stats = await self.get_enhanced_market_stats()
            logger.info(f"市场统计: {stats}")
            
            return results
            
        except Exception as e:
            logger.error(f"批量模拟失败: {e}", exc_info=True)
            return []
    
    async def run_auction_simulation(self, product_id: str, auction_type: AuctionType = AuctionType.ENGLISH,
                                      bidder_count: int = 4, max_rounds: int = 15) -> Optional[Dict[str, Any]]:
        try:
            product = product_manager.get_product(product_id)
            if not product:
                logger.error(f"商品不存在: {product_id}")
                return None

            session = await auction_engine.create_auction(
                product_id=product_id,
                product_name=product.name,
                seller_id=product.seller_id,
                seller_name=product.seller_name,
                starting_price=product.listed_price * 0.7,
                reserve_price=product.listed_price * 0.8,
                auction_type=auction_type,
                max_rounds=max_rounds
            )

            for i in range(bidder_count):
                budget = product.listed_price * random.uniform(0.6, 1.5)
                personality = random.choice(["stingy", "generous", "rational", "impulsive"])
                await auction_engine.register_bidder(
                    auction_id=session.auction_id,
                    bidder_id=f"bidder_{i}",
                    bidder_name=f"竞拍者{i+1}",
                    budget=budget,
                    personality=personality
                )

            result = await auction_engine.run_auction_simulation(session.auction_id)

            if result and result.status == AuctionStatus.COMPLETED:
                logger.info(f"[拍卖] 成交! 赢家: {result.winner_name}, 价格: {result.final_price}")
                if settings.CREDIT_SYSTEM_ENABLED:
                    pass
            else:
                logger.info(f"[拍卖] 未能成交")

            return result.to_dict() if result else None

        except Exception as e:
            logger.error(f"拍卖模拟失败: {e}", exc_info=True)
            return None

    async def run_group_buy_simulation(self, product_id: str, potential_buyer_count: int = 15) -> Optional[Dict[str, Any]]:
        try:
            product = product_manager.get_product(product_id)
            if not product:
                logger.error(f"商品不存在: {product_id}")
                return None

            tiers = [
                GroupBuyTier(3, 5, 0.05, "3人团"),
                GroupBuyTier(5, 10, 0.10, "5人团"),
                GroupBuyTier(10, 20, 0.15, "10人团"),
            ]

            session = await group_buy_engine.create_group_buy(
                product_id=product_id,
                product_name=product.name,
                seller_id=product.seller_id,
                seller_name=product.seller_name,
                original_price=product.listed_price,
                tiers=tiers
            )

            potential_buyers = []
            for i in range(potential_buyer_count):
                budget = product.listed_price * random.uniform(0.5, 1.3)
                personality = random.choice(["stingy", "generous", "rational", "impulsive"])
                potential_buyers.append({
                    "agent_id": f"group_buyer_{i}",
                    "agent_name": f"拼团者{i+1}",
                    "budget": budget,
                    "personality": personality
                })

            result = await group_buy_engine.run_group_buy_simulation(
                group_id=session.group_id,
                potential_buyers=potential_buyers
            )

            if result and result.status.value == "completed":
                logger.info(f"[团购] 成团! {len(result.participants)}人, 价格: {result.final_price}")
            else:
                logger.info(f"[团购] 拼团失败")

            return result.to_dict() if result else None

        except Exception as e:
            logger.error(f"团购模拟失败: {e}", exc_info=True)
            return None

    async def auto_publish_products(self, count: int = 5) -> List[Dict[str, Any]]:
        try:
            import random
            publishers = []
            results = []

            for i in range(count):
                publisher = PublisherAgentFactory.create_publisher(
                    personality_type=random.choice(list(PersonalityType))
                )
                publishers.append(publisher)

            for publisher in publishers:
                try:
                    product = publisher.publish_product()
                    if product:
                        logger.info(f"[自主发布] {publisher.name} 发布商品: {product.name}, 价格: {product.listed_price}")

                        report = await authenticity_verifier.verify_product(
                            product_id=product.product_id,
                            product_name=product.name,
                            seller_id=product.seller_id,
                            product_category=product.category.value if hasattr(product.category, 'value') else str(product.category),
                            claimed_brand=""
                        )
                        logger.info(f"[真伪验证] {product.name}: {report.authenticity_level.value} (评分: {report.overall_score:.2f})")

                        results.append({
                            "product": product.to_dict() if hasattr(product, 'to_dict') else str(product),
                            "authenticity": report.to_dict()
                        })
                except Exception as e:
                    logger.error(f"智能体 {publisher.name} 发布商品失败: {e}")

            return results

        except Exception as e:
            logger.error(f"自主发布商品失败: {e}", exc_info=True)
            return []

    async def submit_transaction_review(self, transaction_id: str, reviewer_id: str,
                                         reviewer_name: str, reviewee_id: str, reviewee_name: str,
                                         ratings: Dict[str, float], tags: List[str] = None,
                                         comment: str = "", reviewer_role: str = "buyer") -> Optional[Dict[str, Any]]:
        try:
            review = await review_system.submit_review(
                transaction_id=transaction_id,
                reviewer_id=reviewer_id,
                reviewer_name=reviewer_name,
                reviewee_id=reviewee_id,
                reviewee_name=reviewee_name,
                ratings=ratings,
                tags=tags or [],
                comment=comment,
                reviewer_role=reviewer_role
            )
            return review.to_dict() if review else None
        except Exception as e:
            logger.error(f"提交评价失败: {e}", exc_info=True)
            return None

    async def auto_review_transaction(self, transaction_id: str, buyer_id: str, buyer_name: str,
                                       seller_id: str, seller_name: str,
                                       final_price: float, initial_price: float,
                                       negotiation_rounds: int, successful: bool) -> Dict[str, Any]:
        try:
            transaction_data = {
                "negotiation_rounds": negotiation_rounds,
                "final_price_ratio": final_price / max(1, initial_price),
                "successful": successful
            }

            buyer_review = await review_system.generate_auto_review(
                transaction_id=transaction_id,
                reviewer_id=buyer_id,
                reviewer_name=buyer_name,
                reviewee_id=seller_id,
                reviewee_name=seller_name,
                transaction_data=transaction_data,
                reviewer_role="buyer"
            )

            seller_review = await review_system.generate_auto_review(
                transaction_id=transaction_id,
                reviewer_id=seller_id,
                reviewer_name=seller_name,
                reviewee_id=buyer_id,
                reviewee_name=buyer_name,
                transaction_data=transaction_data,
                reviewer_role="seller"
            )

            result = {
                "buyer_review": buyer_review.to_dict() if buyer_review else None,
                "seller_review": seller_review.to_dict() if seller_review else None
            }

            logger.info(f"[自动评价] 交易 {transaction_id} 已生成双向评价")
            return result

        except Exception as e:
            logger.error(f"自动评价失败: {e}", exc_info=True)
            return {}

    async def get_negotiation_replay(self, negotiation_id: str) -> Optional[Dict[str, Any]]:
        try:
            recording = await negotiation_replay_manager.get_recording(negotiation_id)
            if recording:
                analysis = await negotiation_replay_manager.analyze_recording(negotiation_id)
                return {
                    "recording": recording,
                    "analysis": analysis
                }
            return None
        except Exception as e:
            logger.error(f"获取谈判回放失败: {e}", exc_info=True)
            return None

    async def get_enhanced_market_stats(self) -> Dict[str, Any]:
        try:
            base_stats = self.get_market_stats()
            
            enhanced_stats = {
                **base_stats,
                "enhanced_features": {}
            }
            
            if settings.CREDIT_SYSTEM_ENABLED:
                credit_stats = credit_scoring_engine.get_statistics()
                enhanced_stats["enhanced_features"]["credit_system"] = credit_stats
            
            if settings.PRICE_PREDICTION_ENABLED:
                price_stats = price_predictor.get_market_overview()
                enhanced_stats["enhanced_features"]["price_prediction"] = {
                    "total_transactions": price_stats.get("total_transactions", 0),
                    "categories_tracked": price_stats.get("categories_tracked", 0)
                }
            
            if settings.STYLE_LEARNING_ENABLED:
                learner_stats = negotiation_style_learner.get_strategy_effectiveness_report()
                enhanced_stats["enhanced_features"]["style_learner"] = {
                    "strategies_tracked": learner_stats.get("total_strategies_tracked", 0)
                }
            
            if settings.RISK_MONITORING_ENABLED:
                risk_stats = risk_warning_engine.get_risk_statistics()
                enhanced_stats["enhanced_features"]["risk_monitoring"] = risk_stats
            
            try:
                auction_stats = await auction_engine.get_statistics()
                enhanced_stats["enhanced_features"]["auction"] = auction_stats
            except Exception:
                pass

            try:
                group_buy_stats = await group_buy_engine.get_statistics()
                enhanced_stats["enhanced_features"]["group_buy"] = group_buy_stats
            except Exception:
                pass

            try:
                review_stats = await review_system.get_statistics()
                enhanced_stats["enhanced_features"]["review_system"] = review_stats
            except Exception:
                pass

            try:
                authenticity_stats = await authenticity_verifier.get_statistics()
                enhanced_stats["enhanced_features"]["authenticity"] = authenticity_stats
            except Exception:
                pass

            try:
                replay_stats = await negotiation_replay_manager.get_statistics()
                enhanced_stats["enhanced_features"]["replay"] = replay_stats
            except Exception:
                pass

            try:
                multilingual_stats = await multilingual_negotiator.get_statistics()
                enhanced_stats["enhanced_features"]["multilingual"] = multilingual_stats
            except Exception:
                pass
            
            health_check = data_recovery_manager.get_system_health_check()
            enhanced_stats["system_health"] = health_check
            
            return enhanced_stats
            
        except Exception as e:
            logger.error(f"获取增强市场统计失败: {e}")
            return self.get_market_stats()
    
    def get_market_stats(self) -> Dict[str, Any]:
        try:
            product_stats = product_manager.get_statistics()
            negotiation_stats = negotiation_engine.get_statistics()
            persistence_stats = data_persistence.get_statistics()
            
            return {
                "products": product_stats,
                "negotiations": negotiation_stats,
                "persistence": persistence_stats,
                "llm_enabled": llm_service.is_enabled()
            }
        except Exception as e:
            logger.error(f"获取市场统计失败: {e}")
            return {}
    
    async def start_server(self):
        try:
            logger.info(f"启动WebSocket服务器: ws://{settings.WS_HOST}:{settings.WS_PORT}")
            
            if settings.DATA_SAVE_ENABLED:
                await data_persistence.start_auto_save()
            
            await ws_server.start()
            self._running = True
            
            logger.info("服务器已启动，按 Ctrl+C 停止")
            
            try:
                while self._running:
                    await asyncio.sleep(1)
            except KeyboardInterrupt:
                logger.info("收到停止信号")
            finally:
                await self.stop_server()
                
        except Exception as e:
            logger.error(f"启动服务器失败: {e}", exc_info=True)
            raise
    
    async def stop_server(self):
        try:
            self._running = False
            
            if settings.DATA_SAVE_ENABLED:
                await data_persistence.stop_auto_save()
            
            if settings.DATA_SAVE_ENABLED and settings.DATA_RECOVERY_ENABLED:
                export_path = data_recovery_manager.export_current_state()
                logger.info(f"状态已导出到: {export_path}")
            
            await ws_server.stop()
            
            logger.info("服务器已停止")
        except Exception as e:
            logger.error(f"停止服务器失败: {e}")


async def main():
    parser = argparse.ArgumentParser(description="虚拟二手交易市场模拟器 (v3.0)")
    
    parser.add_argument("--mode", type=str, default="simulate", 
                       choices=["simulate", "server", "single", "stats", "test", "health", "export", "auction", "groupbuy", "publish", "multilingual"],
                       help="运行模式: simulate(批量模拟), server(启动服务器), single(单谈判测试), stats(查看统计), test(功能测试), health(健康检查), export(导出状态), auction(拍卖模拟), groupbuy(团购模拟), publish(智能体自主发布), multilingual(多语言谈判测试)")
    
    parser.add_argument("--products", type=int, default=settings.SIMULATION_DEFAULT_PRODUCTS,
                       help="商品数量 (默认: %(default)s)")
    
    parser.add_argument("--buyers", type=int, default=settings.SIMULATION_DEFAULT_BUYERS,
                       help="买家数量 (默认: %(default)s)")
    
    parser.add_argument("--product-id", type=str, help="单谈判测试的商品ID")
    
    parser.add_argument("--budget", type=float, default=settings.SIMULATION_DEFAULT_BUDGET,
                       help="买家预算 (默认: %(default)s)")
    
    parser.add_argument("--no-llm", action="store_true", help="禁用LLM，使用规则-based谈判")
    
    parser.add_argument("--save-data", action="store_true", help="强制启用数据持久化")
    
    parser.add_argument("--no-recovery", action="store_true", help="跳过启动时的数据恢复")
    
    parser.add_argument("--no-enhanced", action="store_true", help="禁用所有增强功能")
    
    parser.add_argument("--export-path", type=str, help="导出数据的文件路径")
    
    args = parser.parse_args()
    
    if args.no_llm:
        settings.LLM_ENABLED = False
        logger.info("已禁用LLM，使用规则-based谈判")
    
    if args.save_data:
        settings.DATA_SAVE_ENABLED = True
    
    if args.no_recovery:
        settings.DATA_RECOVERY_AUTO_ON_STARTUP = False
        logger.info("已禁用启动时的数据恢复")
    
    simulator = EnhancedMarketSimulator()
    
    if args.no_enhanced:
        simulator._enhanced_features_enabled = False
        logger.info("已禁用所有增强功能")
    
    try:
        if args.mode == "simulate":
            await simulator.run_batch_simulation(
                product_count=args.products,
                buyer_count=args.buyers
            )
            
        elif args.mode == "server":
            simulator.create_sample_products(args.products)
            await simulator.start_server()
            
        elif args.mode == "single":
            if args.product_id:
                await simulator.run_single_negotiation(args.product_id, args.budget)
            else:
                simulator.create_sample_products(1)
                products = product_manager.list_products(limit=1)
                if products:
                    await simulator.run_single_negotiation(products[0].product_id, args.budget)
                    
        elif args.mode == "stats":
            stats = await simulator.get_enhanced_market_stats()
            print("\n=== 市场统计 (增强版) ===")
            import json
            print(json.dumps(stats, indent=2, ensure_ascii=False, default=str))
            
        elif args.mode == "health":
            print("\n=== 系统健康检查 ===")
            health = data_recovery_manager.get_system_health_check()
            import json
            print(json.dumps(health, indent=2, ensure_ascii=False, default=str))
            
            recovery_status = data_recovery_manager.get_recovery_status()
            if recovery_status:
                print(f"\n最后恢复状态: {recovery_status.status}")
                print(f"  恢复记录数: {recovery_status.records_recovered}")
            
        elif args.mode == "export":
            export_path = args.export_path or settings.DATA_FILE_PATH
            print(f"\n=== 导出系统状态 ===")
            result = data_recovery_manager.export_current_state(export_path)
            if result:
                print(f"✓ 导出成功: {result}")
            else:
                print("✗ 导出失败")
            
        elif args.mode == "auction":
            simulator.create_sample_products(3)
            products = product_manager.list_products(limit=3)
            if products:
                import json
                for product in products:
                    print(f"\n=== 拍卖模拟: {product.name} (原价: {product.listed_price}) ===")
                    result = await simulator.run_auction_simulation(product.product_id, AuctionType.ENGLISH, 4)
                    if result:
                        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))

                print(f"\n=== 拍卖模拟: 荷兰式拍卖 ===")
                result = await simulator.run_auction_simulation(products[0].product_id, AuctionType.DUTCH, 4)
                if result:
                    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))

                print(f"\n=== 拍卖模拟: 密封拍卖 ===")
                result = await simulator.run_auction_simulation(products[0].product_id, AuctionType.SEALED, 4)
                if result:
                    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))

        elif args.mode == "groupbuy":
            simulator.create_sample_products(3)
            products = product_manager.list_products(limit=3)
            if products:
                import json
                for product in products:
                    print(f"\n=== 团购模拟: {product.name} (原价: {product.listed_price}) ===")
                    result = await simulator.run_group_buy_simulation(product.product_id, 12)
                    if result:
                        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))

        elif args.mode == "publish":
            import json
            print(f"\n=== 智能体自主发布商品 ===")
            results = await simulator.auto_publish_products(5)
            for r in results:
                print(f"商品: {r['product'].get('name', 'N/A')}")
                print(f"  真伪: {r['authenticity'].get('authenticity_level', 'N/A')}")
                print(f"  评分: {r['authenticity'].get('overall_score', 0):.2f}")

        elif args.mode == "multilingual":
            import json
            print(f"\n=== 多语言谈判测试 ===")
            languages = multilingual_negotiator.get_supported_languages()
            print(f"支持的语言: {len(languages)}种")
            for lang in languages:
                print(f"  - {lang['code']}: {lang['name']}")

            test_langs = [NegotiationLanguage.ZH_CN, NegotiationLanguage.EN_US, NegotiationLanguage.JA_JP]
            for lang in test_langs:
                print(f"\n--- {lang.value} ---")
                for personality in ["stingy", "generous", "rational", "impulsive"]:
                    prompt = multilingual_negotiator.build_negotiation_prompt(
                        personality=personality,
                        role="buyer",
                        language=lang,
                        product_name="iPhone 13 Pro",
                        product_price=5000,
                        budget=4000,
                        round_num=1,
                        max_rounds=10,
                        opponent_last_message="这个价格已经很便宜了",
                        current_offer=4500
                    )
                    print(f"  [{personality}] 开场白: {multilingual_negotiator.get_opening_message(personality, 'buyer', lang)}")

        elif args.mode == "test":
            logger.info("=== 功能测试模式 (增强版 v2.0) ===")
            
            simulator.create_sample_products(5)
            
            products = product_manager.list_products()
            print(f"\n商品数量: {len(products)}")
            
            buyers = simulator.create_sample_buyers(3)
            print(f"买家数量: {len(buyers)}")
            
            for buyer in buyers[:1]:
                matches = matching_engine.find_matches_with_preference(
                    preference=BuyerPreference(
                        budget=buyer.budget,
                        personality=buyer.personality.personality_type,
                        preferred_categories=[ProductCategory.ELECTRONICS],
                        require_category_match=False
                    ),
                    min_score=0.4,
                    max_results=3
                )
                
                print(f"\n买家 {buyer.name} (预算: {buyer.budget:.0f}) 匹配结果:")
                for match in matches:
                    print(f"  - {match.product_name}: 价格={match.listed_price}, 匹配分={match.match_score:.2f}")
            
            if settings.CREDIT_SYSTEM_ENABLED:
                print("\n=== 信用评分系统测试 ===")
                credit_stats = credit_scoring_engine.get_statistics()
                print(f"信用档案数: {credit_stats.get('total_profiles', 0)}")
                print(f"平均信用分: {credit_stats.get('avg_credit_score', 0)}")
            
            if settings.PRICE_PREDICTION_ENABLED:
                print("\n=== 价格预测系统测试 ===")
                price_stats = price_predictor.get_market_overview()
                print(f"价格记录数: {price_stats.get('total_transactions', 0)}")
            
            if products:
                print("\n启动单谈判测试...")
                result = await simulator.run_single_negotiation(products[0].product_id, 8000)
                if result:
                    print(f"谈判结果: {'成功' if result.get('success') else '失败'}")
            
            stats = await simulator.get_enhanced_market_stats()
            print("\n=== 最终统计 ===")
            import json
            print(json.dumps(stats, indent=2, ensure_ascii=False, default=str))
            
    except KeyboardInterrupt:
        logger.info("用户中断操作")
    except Exception as e:
        logger.error(f"主程序异常: {e}", exc_info=True)
        raise
    finally:
        logger.info("程序结束")


if __name__ == "__main__":
    asyncio.run(main())
