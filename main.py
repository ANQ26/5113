"""
虚拟二手交易市场 - 主入口文件
高并发多智能体谈判系统

功能特性:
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
from typing import Dict, Any, Optional, List
from datetime import datetime
from pathlib import Path

from config.settings import settings
from agents.factory import AgentFactory
from agents.personality import PersonalityType, PersonalityFactory
from agents.buyer import BuyerAgent
from agents.seller import SellerAgent
from products.manager import product_manager
from products.product import ProductCategory, ProductCondition, ProductStatus
from matching.matcher import matching_engine, BuyerPreference, MatchResult
from negotiation.engine import negotiation_engine, llm_service
from negotiation.context import NegotiationContext
from websocket_server.server import ws_server, connection_manager
from websocket_server.handlers import WebSocketMessage, EventType
from visualization.heatmap import heatmap_generator, TransactionData
from data.persistence import data_persistence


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
    ("iPhone 13 Pro", "二手iPhone 13 Pro，256GB，外观完好，功能正常", ProductCategory.ELECTRONICS, 5000, 6999),
    ("MacBook Pro 14寸", "2021款MacBook Pro，M1 Pro芯片，16GB内存，512GB SSD", ProductCategory.ELECTRONICS, 10000, 12999),
    ("索尼WH-1000XM4", "索尼降噪耳机，黑色，几乎全新，配件齐全", ProductCategory.ELECTRONICS, 800, 1199),
    ("尼康D750相机", "尼康D750全画幅相机，配24-120镜头，快门次数低", ProductCategory.ELECTRONICS, 4500, 6999),
    ("iPad Air 4", "iPad Air 4代，64GB，WiFi版，带Apple Pencil", ProductCategory.ELECTRONICS, 2800, 3999),
    ("北欧风格三人沙发", "宜家北欧风格三人沙发，布艺，深灰色", ProductCategory.FURNITURE, 1200, 1999),
    ("实木餐桌套装", "实木餐桌，带4把椅子，胡桃木色", ProductCategory.FURNITURE, 1800, 2999),
    ("三体全集", "三体全集，精装版，刘慈欣签名版", ProductCategory.BOOKS, 80, 198),
    ("经典文学套装", "百年孤独、霍乱时期的爱情、追风筝的人等经典文学", ProductCategory.BOOKS, 150, 299),
    ("捷安特山地车", "捷安特ATX830山地自行车，27速，油碟", ProductCategory.SPORTS, 1500, 2499),
    ("瑜伽健身套装", "瑜伽垫、瑜伽砖、弹力带、瑜伽球", ProductCategory.SPORTS, 120, 199),
    ("乐高城市系列", "乐高城市系列警察局，完整套装，带说明书", ProductCategory.TOYS, 280, 499),
    ("变形金刚收藏版", "变形金刚擎天柱MPM-12，收藏级", ProductCategory.TOYS, 450, 799),
    ("品牌男士西装", "品牌男士西装套装，深灰色，L码，9成新", ProductCategory.CLOTHING, 300, 599),
    ("女士连衣裙套装", "品牌女士连衣裙，夏季款，M码，几乎全新", ProductCategory.CLOTHING, 180, 359),
    ("丰田卡罗拉", "2018款丰田卡罗拉，1.2T，里程5万公里", ProductCategory.VEHICLES, 45000, 69999),
    ("小牛电动车", "小牛NQi电动车，续航50公里，带牌照", ProductCategory.VEHICLES, 2800, 4599),
    ("德龙咖啡机", "德龙全自动咖啡机，带奶泡功能", ProductCategory.HOME, 800, 1499),
    ("小米空气净化器Pro", "小米空气净化器Pro，滤芯剩余80%", ProductCategory.HOME, 500, 899),
    ("HomePod mini", "Apple HomePod mini，白色，功能正常", ProductCategory.ELECTRONICS, 400, 699),
]


class MarketSimulator:
    def __init__(self):
        self._running = False
        self._simulation_tasks: List[asyncio.Task] = []
        self._lock = asyncio.Lock()
        
        self._setup_callbacks()
        self._ensure_directories()
    
    def _ensure_directories(self):
        try:
            Path(settings.DATA_FILE_PATH).parent.mkdir(parents=True, exist_ok=True)
            Path(settings.LOG_FILE_PATH).parent.mkdir(parents=True, exist_ok=True)
            logger.info("数据和日志目录已创建")
        except Exception as e:
            logger.warning(f"创建目录失败: {e}")
    
    def _setup_callbacks(self):
        negotiation_engine.register_ws_callback(self._on_negotiation_ws_event)
        negotiation_engine.register_callback('deal_made', self._on_deal_made)
        negotiation_engine.register_callback('negotiation_completed', self._on_negotiation_completed)
    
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
            
            logger.info(f"[热力图] 已记录交易数据")
            
        except Exception as e:
            logger.error(f"交易达成回调处理失败: {e}", exc_info=True)
    
    def _on_negotiation_completed(self, result):
        try:
            logger.info(f"[回调] 谈判完成 - 成功: {result.success}")
            
            if settings.DATA_SAVE_ENABLED:
                data_persistence.add_negotiation(result.to_dict())
                
        except Exception as e:
            logger.error(f"谈判完成回调处理失败: {e}", exc_info=True)
    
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
                tags=[template[2].value]
            )
            
            logger.info(f"创建商品: {product.name} - 价格: {product.listed_price}元")
        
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
                    tags=[template[2].value]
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
            
            logger.info("=== 启动批量市场模拟 ===")
            logger.info(f"配置: 商品={product_count}, 买家={buyer_count}")
            logger.info(f"LLM启用: {llm_service.is_enabled()}")
            logger.info(f"最大并发: {settings.MAX_CONCURRENT_NEGOTIATIONS}")
            logger.info(f"数据持久化: {settings.DATA_SAVE_ENABLED}")
            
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
                            
                            context = negotiation_engine.create_negotiation(
                                product=product,
                                buyer=buyer,
                                seller=seller
                            )
                            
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
            
            stats = self.get_market_stats()
            logger.info(f"市场统计: {stats}")
            
            return results
            
        except Exception as e:
            logger.error(f"批量模拟失败: {e}", exc_info=True)
            return []
    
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
            
            await ws_server.stop()
            
            logger.info("服务器已停止")
        except Exception as e:
            logger.error(f"停止服务器失败: {e}")


async def main():
    parser = argparse.ArgumentParser(description="虚拟二手交易市场模拟器")
    
    parser.add_argument("--mode", type=str, default="simulate", 
                       choices=["simulate", "server", "single", "stats", "test"],
                       help="运行模式: simulate(批量模拟), server(启动服务器), single(单谈判测试), stats(查看统计), test(功能测试)")
    
    parser.add_argument("--products", type=int, default=settings.SIMULATION_DEFAULT_PRODUCTS,
                       help="商品数量 (默认: %(default)s)")
    
    parser.add_argument("--buyers", type=int, default=settings.SIMULATION_DEFAULT_BUYERS,
                       help="买家数量 (默认: %(default)s)")
    
    parser.add_argument("--product-id", type=str, help="单谈判测试的商品ID")
    
    parser.add_argument("--budget", type=float, default=settings.SIMULATION_DEFAULT_BUDGET,
                       help="买家预算 (默认: %(default)s)")
    
    parser.add_argument("--no-llm", action="store_true", help="禁用LLM，使用规则-based谈判")
    
    parser.add_argument("--save-data", action="store_true", help="强制启用数据持久化")
    
    args = parser.parse_args()
    
    if args.no_llm:
        settings.LLM_ENABLED = False
        logger.info("已禁用LLM，使用规则-based谈判")
    
    if args.save_data:
        settings.DATA_SAVE_ENABLED = True
    
    simulator = MarketSimulator()
    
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
            stats = simulator.get_market_stats()
            print("\n=== 市场统计 ===")
            import json
            print(json.dumps(stats, indent=2, ensure_ascii=False, default=str))
            
        elif args.mode == "test":
            logger.info("=== 功能测试模式 ===")
            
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
            
            if products:
                print("\n启动单谈判测试...")
                result = await simulator.run_single_negotiation(products[0].product_id, 8000)
                if result:
                    print(f"谈判结果: {'成功' if result.get('success') else '失败'}")
            
            stats = simulator.get_market_stats()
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
