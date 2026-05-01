"""
虚拟二手交易市场 - 主入口文件
高并发多智能体谈判系统
"""
import asyncio
import logging
import argparse
from typing import Dict, Any, Optional
from datetime import datetime

from config.settings import settings
from agents.factory import AgentFactory
from agents.personality import PersonalityType, PersonalityFactory
from products.manager import product_manager
from products.product import ProductCategory, ProductCondition
from matching.matcher import matching_engine
from negotiation.engine import negotiation_engine, NegotiationContext
from websocket_server.server import ws_server
from visualization.heatmap import heatmap_generator, TransactionData


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class MarketSimulator:
    def __init__(self):
        self._running = False
        self._simulation_tasks = []
        
        negotiation_engine.register_callback('deal_made', self._on_deal_made)
        negotiation_engine.register_callback('negotiation_completed', self._on_negotiation_completed)
    
    def create_sample_products(self, count: int = 20):
        logger.info(f"创建 {count} 个示例商品...")
        
        product_templates = [
            ("iPhone 13 Pro", "二手iPhone 13 Pro，256GB，外观完好", ProductCategory.ELECTRONICS, 6000, 8000),
            ("MacBook Pro 14寸", "2021款MacBook Pro，M1 Pro芯片，16GB内存", ProductCategory.ELECTRONICS, 12000, 15000),
            ("索尼降噪耳机", "索尼WH-1000XM4，黑色，几乎全新", ProductCategory.ELECTRONICS, 800, 1200),
            ("尼康D750相机", "尼康D750全画幅相机，配24-120镜头", ProductCategory.ELECTRONICS, 5000, 8000),
            ("iPad Air 4", "iPad Air 4代，64GB，WiFi版", ProductCategory.ELECTRONICS, 3000, 4500),
            ("北欧风格沙发", "宜家北欧风格三人沙发，布艺", ProductCategory.FURNITURE, 1500, 3000),
            ("实木餐桌", "实木餐桌，带4把椅子", ProductCategory.FURNITURE, 2000, 4000),
            ("书籍套装 - 三体", "三体全集，精装版", ProductCategory.BOOKS, 50, 150),
            ("书籍套装 - 百年孤独", "百年孤独、霍乱时期的爱情等经典文学", ProductCategory.BOOKS, 100, 300),
            ("山地自行车", "捷安特山地自行车，27速", ProductCategory.SPORTS, 800, 1500),
            ("瑜伽垫套装", "瑜伽垫、瑜伽砖、弹力带", ProductCategory.SPORTS, 100, 200),
            ("乐高积木套装", "乐高城市系列，完整套装", ProductCategory.TOYS, 300, 600),
            ("变形金刚玩具", "变形金刚擎天柱，收藏级", ProductCategory.TOYS, 200, 500),
            ("男士西装", "品牌男士西装，深灰色，L码", ProductCategory.CLOTHING, 300, 800),
            ("女士连衣裙", "品牌女士连衣裙，夏季款，M码", ProductCategory.CLOTHING, 200, 500),
            ("二手汽车", "2018款丰田卡罗拉，里程5万公里", ProductCategory.VEHICLES, 50000, 80000),
            ("电动车", "小牛电动车，续航40公里", ProductCategory.VEHICLES, 2000, 4000),
            ("咖啡机", "德龙全自动咖啡机", ProductCategory.HOME, 1000, 2000),
            ("空气净化器", "小米空气净化器Pro", ProductCategory.HOME, 500, 1000),
            ("智能音箱", "HomePod mini，白色", ProductCategory.ELECTRONICS, 400, 800),
        ]
        
        seller_agents = AgentFactory.create_sellers_batch(
            count=count,
            min_price=100,
            max_price=10000
        )
        
        for i in range(min(count, len(product_templates))):
            template = product_templates[i]
            seller = seller_agents[i % len(seller_agents)]
            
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
    
    def create_sample_buyers(self, count: int = 30):
        logger.info(f"创建 {count} 个示例买家...")
        
        buyers = AgentFactory.create_buyers_batch(
            count=count,
            min_budget=500,
            max_budget=15000
        )
        
        for buyer in buyers:
            logger.info(f"创建买家: {buyer.name} - 预算: {buyer.budget:.0f}元 - 性格: {buyer.personality.name}")
        
        return buyers
    
    async def run_single_negotiation(self, product_id: str, buyer_budget: float = 5000):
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
        
        result = await negotiation_engine.run_negotiation_async(
            context=context,
            buyer=buyer,
            seller=seller,
            product=product
        )
        
        if result.success:
            logger.info(f"✓ 谈判成功! 成交价: {result.final_price}元")
            logger.info(f"  谈判轮次: {result.total_rounds}")
            logger.info(f"  价格历史: {result.price_history}")
        else:
            logger.info(f"✗ 谈判失败")
            logger.info(f"  谈判轮次: {result.total_rounds}")
        
        return result
    
    async def run_batch_simulation(self, product_count: int = 10, buyer_count: int = 20):
        logger.info("=== 启动批量市场模拟 ===")
        
        self.create_sample_products(product_count)
        buyers = self.create_sample_buyers(buyer_count)
        
        products = product_manager.list_products(limit=product_count)
        
        negotiation_tasks = []
        for product in products:
            matches = matching_engine.find_matches_for_buyer(
                buyer_budget=10000,
                buyer_personality=PersonalityType.RATIONAL,
                min_score=0.3
            )
            
            if matches:
                for match in matches[:1]:
                    buyer = AgentFactory.create_buyer(
                        budget=match.product.listed_price * 1.2,
                        personality_type=PersonalityFactory.random_personality().personality_type
                    )
                    
                    seller = AgentFactory.create_seller(
                        listed_price=match.product.listed_price,
                        personality_type=PersonalityFactory.random_personality().personality_type
                    )
                    
                    context = negotiation_engine.create_negotiation(
                        product=match.product,
                        buyer=buyer,
                        seller=seller
                    )
                    
                    task = negotiation_engine.run_negotiation_async(
                        context=context,
                        buyer=buyer,
                        seller=seller,
                        product=match.product
                    )
                    negotiation_tasks.append(task)
        
        logger.info(f"开始 {len(negotiation_tasks)} 个并行谈判...")
        results = await asyncio.gather(*negotiation_tasks, return_exceptions=True)
        
        success_count = sum(1 for r in results if not isinstance(r, Exception) and r.success)
        logger.info(f"=== 批量模拟完成 ===")
        logger.info(f"总谈判数: {len(results)}")
        logger.info(f"成功数: {success_count}")
        logger.info(f"成功率: {success_count/len(results)*100:.1f}%")
        
        return results
    
    def _on_deal_made(self, context: NegotiationContext, final_price: float):
        logger.info(f"[回调] 交易达成! 商品: {context.product_name}, 价格: {final_price}元")
        
        transaction = TransactionData(
            transaction_id=context.negotiation_id,
            product_id=context.product_id,
            product_name=context.product_name,
            product_category=context.product_details.get("category", "other"),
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
        logger.info(f"[热力图] 已记录交易数据")
    
    def _on_negotiation_completed(self, result):
        logger.info(f"[回调] 谈判完成 - 成功: {result.success}")
    
    async def start_server(self):
        logger.info(f"启动WebSocket服务器: ws://{settings.WS_HOST}:{settings.WS_PORT}")
        await ws_server.start()
        self._running = True
        
        try:
            while self._running:
                await asyncio.sleep(1)
        finally:
            await ws_server.stop()
    
    def get_market_stats(self) -> Dict[str, Any]:
        return {
            "products": product_manager.get_statistics(),
            "negotiations": negotiation_engine.get_statistics(),
            "visualization": heatmap_generator.get_statistics()
        }


async def main():
    parser = argparse.ArgumentParser(description="虚拟二手交易市场模拟器")
    parser.add_argument("--mode", type=str, default="simulate", 
                       choices=["simulate", "server", "single", "stats"],
                       help="运行模式: simulate(批量模拟), server(启动服务器), single(单谈判测试), stats(查看统计)")
    parser.add_argument("--products", type=int, default=10, help="商品数量")
    parser.add_argument("--buyers", type=int, default=20, help="买家数量")
    parser.add_argument("--product-id", type=str, help="单谈判测试的商品ID")
    parser.add_argument("--budget", type=float, default=5000, help="买家预算")
    
    args = parser.parse_args()
    
    simulator = MarketSimulator()
    
    if args.mode == "simulate":
        await simulator.run_batch_simulation(
            product_count=args.products,
            buyer_count=args.buyers
        )
        
        stats = simulator.get_market_stats()
        print("\n=== 市场统计 ===")
        print(f"商品统计: {stats['products']}")
        print(f"谈判统计: {stats['negotiations']}")
        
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
        print("=== 市场统计 ===")
        print(f"商品: {stats['products']}")
        print(f"谈判: {stats['negotiations']}")
        print(f"可视化: {stats['visualization']}")


if __name__ == "__main__":
    asyncio.run(main())
