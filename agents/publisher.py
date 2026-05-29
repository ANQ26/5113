"""
智能体自主发布商品模块
AI Agent自主完成商品上架全流程：市场分析、定价策略、描述生成、标签提取、上架发布
"""
import random
import logging
import uuid
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime
from enum import Enum

from .base import BaseAgent, AgentState
from .personality import PersonalityType, PersonalityFactory, Personality
from products.product import Product, ProductCategory, ProductCondition, ProductStatus
from products.manager import product_manager
from config.settings import settings

logger = logging.getLogger(__name__)


class PublishStrategy(str, Enum):
    AGGRESSIVE = "aggressive"
    CONSERVATIVE = "conservative"
    MARKET_DRIVEN = "market_driven"
    QUICK_SALE = "quick_sale"


class MarketInsight:
    def __init__(self, category: ProductCategory):
        self.category = category
        self.avg_price: float = 0.0
        self.demand_level: float = 0.5
        self.competition_level: float = 0.5
        self.trending_tags: List[str] = []
        self.recommended_price_range: Tuple[float, float] = (0, 0)
        self.best_time_to_list: str = "anytime"
        self.analyzed_at: datetime = datetime.now()


class PublishDecision:
    def __init__(self):
        self.should_publish: bool = False
        self.product_name: str = ""
        self.description: str = ""
        self.category: ProductCategory = ProductCategory.OTHER
        self.condition: ProductCondition = ProductCondition.GOOD
        self.base_price: float = 0.0
        self.listed_price: float = 0.0
        self.market_price: float = 0.0
        self.tags: List[str] = []
        self.strategy: PublishStrategy = PublishStrategy.MARKET_DRIVEN
        self.confidence: float = 0.0
        self.reasoning: str = ""
        self.market_insight: Optional[MarketInsight] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "should_publish": self.should_publish,
            "product_name": self.product_name,
            "description": self.description,
            "category": self.category.value,
            "condition": self.condition.value,
            "base_price": self.base_price,
            "listed_price": self.listed_price,
            "market_price": self.market_price,
            "tags": self.tags,
            "strategy": self.strategy.value,
            "confidence": self.confidence,
            "reasoning": self.reasoning
        }


class PublishValidationResult:
    def __init__(self):
        self.passed: bool = True
        self.rejection_reasons: List[str] = []

    def fail(self, reason: str):
        self.passed = False
        self.rejection_reasons.append(reason)

    def to_dict(self) -> Dict[str, Any]:
        return {"passed": self.passed, "rejection_reasons": self.rejection_reasons}


class PublishRecord:
    def __init__(self, product_id: str, decision: PublishDecision):
        self.record_id: str = str(uuid.uuid4())
        self.product_id = product_id
        self.decision = decision
        self.published_at: datetime = datetime.now()
        self.status: str = "active"
        self.views: int = 0
        self.inquiries: int = 0
        self.sold: bool = False
        self.sold_price: Optional[float] = None
        self.performance_score: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "record_id": self.record_id,
            "product_id": self.product_id,
            "decision": self.decision.to_dict(),
            "published_at": self.published_at.isoformat(),
            "status": self.status,
            "views": self.views,
            "inquiries": self.inquiries,
            "sold": self.sold,
            "sold_price": self.sold_price,
            "performance_score": self.performance_score
        }


PRODUCT_KNOWLEDGE_BASE = {
    ProductCategory.ELECTRONICS: {
        "templates": [
            ("iPhone {ver} {storage}", "二手iPhone {ver}，{storage}存储，外观{cond}，功能正常，电池健康度{battery}%"),
            ("MacBook {model}", "{year}款MacBook {model}，{chip}芯片，{ram}内存，{ssd} SSD"),
            ("iPad {model}", "iPad {model}，{storage}，{conn}版，屏幕无划痕"),
            ("索尼{model}耳机", "索尼{model}降噪耳机，{color}色，配件齐全"),
            ("华为Mate {ver}", "华为Mate {ver}，{storage}，{color}色，{cond}"),
        ],
        "price_ranges": {"low": (500, 2000), "mid": (2000, 8000), "high": (8000, 20000)},
        "common_tags": ["数码", "手机", "电脑", "耳机", "平板", "智能", "二手"],
        "brand_tags": ["apple", "huawei", "xiaomi", "sony", "samsung"],
    },
    ProductCategory.FURNITURE: {
        "templates": [
            ("{style}风格{type}", "{brand}{style}风格{type}，{material}材质，{color}色，{cond}"),
            ("实木{type}", "实木{type}，{wood}木，{spec}，做工精细"),
        ],
        "price_ranges": {"low": (200, 800), "mid": (800, 3000), "high": (3000, 10000)},
        "common_tags": ["家具", "实木", "沙发", "桌子", "椅子", "柜子"],
        "brand_tags": ["ikea", "muji", "曲美", "全友"],
    },
    ProductCategory.CLOTHING: {
        "templates": [
            ("{brand}男士{type}", "{brand}男士{type}，{color}色，{size}码，{cond}"),
            ("{brand}女士{type}", "{brand}女士{type}，{season}款，{size}码，{cond}"),
        ],
        "price_ranges": {"low": (50, 200), "mid": (200, 800), "high": (800, 3000)},
        "common_tags": ["服装", "男装", "女装", "品牌", "潮流"],
        "brand_tags": ["nike", "adidas", "uniqlo", "zara", "gucci"],
    },
    ProductCategory.BOOKS: {
        "templates": [
            ("{title}", "{title}，{edition}，{cond}，无缺页无笔记"),
            ("{genre}套装", "{genre}经典套装，含{count}本，{edition}"),
        ],
        "price_ranges": {"low": (10, 50), "mid": (50, 200), "high": (200, 500)},
        "common_tags": ["图书", "小说", "教材", "绝版", "签名"],
        "brand_tags": ["人民文学", "中信", "机械工业"],
    },
    ProductCategory.SPORTS: {
        "templates": [
            ("{brand}{type}", "{brand}{type}，{spec}，{cond}"),
            ("{activity}装备套装", "{activity}全套装备，含{items}"),
        ],
        "price_ranges": {"low": (50, 300), "mid": (300, 1500), "high": (1500, 5000)},
        "common_tags": ["运动", "健身", "户外", "骑行", "瑜伽"],
        "brand_tags": ["nike", "adidas", "giant", "decathlon"],
    },
    ProductCategory.HOME: {
        "templates": [
            ("{brand}{type}", "{brand}{type}，{feature}，{cond}"),
            ("智能{type}", "智能{type}，{brand}品牌，{feature}"),
        ],
        "price_ranges": {"low": (50, 300), "mid": (300, 1500), "high": (1500, 5000)},
        "common_tags": ["家电", "厨房", "智能家居", "清洁"],
        "brand_tags": ["xiaomi", "dyson", "philips", "midea"],
    },
    ProductCategory.VEHICLES: {
        "templates": [
            ("{brand}{model}", "{year}款{brand}{model}，{engine}，里程{km}万公里"),
            ("{brand}电动车", "{brand}电动车，续航{range}公里，{cond}"),
        ],
        "price_ranges": {"low": (1000, 5000), "mid": (5000, 50000), "high": (50000, 200000)},
        "common_tags": ["汽车", "电动车", "摩托", "代步"],
        "brand_tags": ["toyota", "honda", "niu", "tesla"],
    },
    ProductCategory.TOYS: {
        "templates": [
            ("{brand}{type}", "{brand}{type}，{spec}，{cond}"),
            ("收藏版{name}", "收藏版{name}，限量版，{cond}，含原包装"),
        ],
        "price_ranges": {"low": (20, 100), "mid": (100, 500), "high": (500, 2000)},
        "common_tags": ["玩具", "收藏", "乐高", "模型", "手办"],
        "brand_tags": ["lego", "bandai", "hasbro", "mattel"],
    },
}


class PublisherAgent(BaseAgent):
    """智能体自主发布商品Agent，能独立完成市场分析、定价、描述生成和上架"""

    publish_strategy: PublishStrategy = PublishStrategy.MARKET_DRIVEN
    publish_history: List[Dict[str, Any]] = []
    total_published: int = 0
    total_sold: int = 0
    revenue: float = 0.0
    expertise_categories: List[str] = []
    market_knowledge: Dict[str, Any] = {}

    def __init__(self, **data):
        if 'budget' not in data:
            data['budget'] = 0.0
        if 'initial_budget' not in data:
            data['initial_budget'] = data['budget']
        super().__init__(**data)
        if not self.expertise_categories:
            self.expertise_categories = random.sample(
                [c.value for c in ProductCategory], k=random.randint(2, 4)
            )

    def generate_response(self, negotiation_context: Dict[str, Any], counter_message: str) -> str:
        return f"作为发布者，我专注于商品上架。当前已发布 {self.total_published} 件商品。"

    def decide_price(self, base_price: float, round_number: int, max_rounds: int) -> float:
        return base_price

    def evaluate_offer(self, price: float, product_details: Dict[str, Any], round_number: int) -> bool:
        return price >= product_details.get('base_price', 0) * 0.8

    def analyze_market(self, category: ProductCategory) -> MarketInsight:
        insight = MarketInsight(category)

        existing_products = product_manager.list_products(category=category, status=ProductStatus.AVAILABLE)

        if existing_products:
            prices = [p.listed_price for p in existing_products]
            insight.avg_price = sum(prices) / len(prices)
            insight.competition_level = min(1.0, len(existing_products) / 20.0)

            all_tags = []
            for p in existing_products:
                all_tags.extend(p.tags)
            tag_counts = {}
            for tag in all_tags:
                tag_counts[tag] = tag_counts.get(tag, 0) + 1
            insight.trending_tags = sorted(tag_counts, key=tag_counts.get, reverse=True)[:10]
        else:
            kb = PRODUCT_KNOWLEDGE_BASE.get(category, {})
            price_range = kb.get("price_ranges", {}).get("mid", (500, 3000))
            insight.avg_price = (price_range[0] + price_range[1]) / 2
            insight.competition_level = 0.2

        insight.demand_level = max(0.3, 1.0 - insight.competition_level * 0.5)

        kb = PRODUCT_KNOWLEDGE_BASE.get(category, {})
        price_ranges = kb.get("price_ranges", {})
        mid_range = price_ranges.get("mid", (500, 3000))
        insight.recommended_price_range = mid_range

        if insight.avg_price > 0:
            low_bound = insight.avg_price * 0.7
            high_bound = insight.avg_price * 1.3
            insight.recommended_price_range = (low_bound, high_bound)

        return insight

    def generate_product_concept(self, category: Optional[ProductCategory] = None) -> PublishDecision:
        decision = PublishDecision()

        if category is None:
            category = random.choice([
                ProductCategory(c) for c in self.expertise_categories
            ])

        decision.category = category

        insight = self.analyze_market(category)
        decision.market_insight = insight

        kb = PRODUCT_KNOWLEDGE_BASE.get(category, {})
        templates = kb.get("templates", [("商品", "一件二手商品")])
        template = random.choice(templates)

        name, desc = self._fill_template(template, category)
        decision.product_name = name
        decision.description = desc

        decision.condition = random.choice([
            ProductCondition.LIKE_NEW,
            ProductCondition.GOOD,
            ProductCondition.GOOD,
            ProductCondition.FAIR
        ])

        decision.tags = self._generate_tags(category, name, kb)

        return decision

    def decide_pricing(self, decision: PublishDecision) -> PublishDecision:
        insight = decision.market_insight
        if not insight:
            insight = self.analyze_market(decision.category)
            decision.market_insight = insight

        low, high = insight.recommended_price_range
        condition_factor = {
            ProductCondition.NEW: 1.0,
            ProductCondition.LIKE_NEW: 0.9,
            ProductCondition.GOOD: 0.75,
            ProductCondition.FAIR: 0.6,
            ProductCondition.POOR: 0.4
        }.get(decision.condition, 0.7)

        base = random.uniform(low, high) * condition_factor

        if self.publish_strategy == PublishStrategy.AGGRESSIVE:
            decision.base_price = base * 1.1
            decision.listed_price = base * 1.25
            decision.market_price = base * 1.15
        elif self.publish_strategy == PublishStrategy.CONSERVATIVE:
            decision.base_price = base * 0.9
            decision.listed_price = base * 1.05
            decision.market_price = base
        elif self.publish_strategy == PublishStrategy.QUICK_SALE:
            decision.base_price = base * 0.75
            decision.listed_price = base * 0.85
            decision.market_price = base * 0.9
        else:
            decision.base_price = base
            decision.listed_price = base * 1.1
            decision.market_price = base * 1.05

        if self.personality.personality_type == PersonalityType.STINGY:
            decision.listed_price *= 1.15
        elif self.personality.personality_type == PersonalityType.GENEROUS:
            decision.listed_price *= 0.9
        elif self.personality.personality_type == PersonalityType.IMPULSIVE:
            decision.listed_price *= random.uniform(0.85, 1.2)

        decision.base_price = round(decision.base_price, 2)
        decision.listed_price = round(decision.listed_price, 2)
        decision.market_price = round(decision.market_price, 2)

        if insight.competition_level > 0.7:
            decision.listed_price *= 0.95
        elif insight.demand_level > 0.7:
            decision.listed_price *= 1.05

        decision.listed_price = round(decision.listed_price, 2)

        return decision

    def evaluate_publish_decision(self, decision: PublishDecision) -> PublishDecision:
        confidence = 0.5

        if decision.market_insight:
            if decision.market_insight.demand_level > 0.6:
                confidence += 0.15
            if decision.market_insight.competition_level < 0.5:
                confidence += 0.1

        if decision.listed_price > 0 and decision.market_price > 0:
            price_ratio = decision.listed_price / decision.market_price
            if 0.9 <= price_ratio <= 1.2:
                confidence += 0.15
            elif price_ratio > 1.5:
                confidence -= 0.2

        if len(decision.tags) >= 5:
            confidence += 0.1

        if decision.category.value in self.expertise_categories:
            confidence += 0.1

        decision.confidence = max(0.1, min(1.0, confidence))
        decision.should_publish = decision.confidence >= 0.4
        decision.strategy = self.publish_strategy

        reasons = []
        if decision.market_insight and decision.market_insight.demand_level > 0.6:
            reasons.append("市场需求旺盛")
        if decision.market_insight and decision.market_insight.competition_level < 0.5:
            reasons.append("竞争压力较小")
        if decision.confidence >= 0.7:
            reasons.append("综合评估优秀")
        elif decision.confidence >= 0.5:
            reasons.append("综合评估良好")
        else:
            reasons.append("评估一般但仍可上架")
        decision.reasoning = "；".join(reasons) if reasons else "基于市场分析决策"

        return decision

    def publish_product(self, decision: Optional[PublishDecision] = None,
                        category: Optional[ProductCategory] = None) -> Optional[Product]:
        if decision is None:
            decision = self.generate_product_concept(category)
            decision = self.decide_pricing(decision)
            decision = self.evaluate_publish_decision(decision)

        if not decision.should_publish:
            logger.info(f"[发布Agent] {self.name} 决定不发布: 置信度={decision.confidence:.2f}")
            return None

        validation = self._validate_publish_decision(decision)
        if not validation.passed:
            logger.warning(f"[发布Agent] {self.name} 发布被拒绝: {validation.rejection_reasons}")
            return None

        product = product_manager.create_product(
            name=decision.product_name,
            description=decision.description,
            category=decision.category,
            base_price=decision.base_price,
            listed_price=decision.listed_price,
            market_price=decision.market_price,
            condition=decision.condition,
            seller_id=self.agent_id,
            seller_name=self.name,
            tags=decision.tags
        )

        record = PublishRecord(product_id=product.product_id, decision=decision)
        self.publish_history.append(record.to_dict())
        self.total_published += 1

        logger.info(f"[发布Agent] {self.name} 自主发布商品: {product.name}")
        logger.info(f"  类别: {decision.category.value}, 定价: {decision.listed_price}元")
        logger.info(f"  策略: {decision.strategy.value}, 置信度: {decision.confidence:.2f}")
        logger.info(f"  原因: {decision.reasoning}")

        return product

    def batch_publish(self, count: int = 5,
                      categories: Optional[List[ProductCategory]] = None) -> List[Product]:
        published = []
        target_categories = categories or [ProductCategory(c) for c in self.expertise_categories]

        for i in range(count):
            category = random.choice(target_categories)
            product = self.publish_product(category=category)
            if product:
                published.append(product)

        logger.info(f"[发布Agent] {self.name} 批量发布完成: {len(published)}/{count} 件商品")
        return published

    def get_publish_statistics(self) -> Dict[str, Any]:
        return {
            "agent_id": self.agent_id,
            "name": self.name,
            "strategy": self.publish_strategy.value,
            "total_published": self.total_published,
            "total_sold": self.total_sold,
            "revenue": self.revenue,
            "expertise": self.expertise_categories,
            "sell_through_rate": self.total_sold / max(1, self.total_published),
            "avg_revenue_per_item": self.revenue / max(1, self.total_sold)
        }

    def _validate_publish_decision(self, decision: PublishDecision) -> PublishValidationResult:
        result = PublishValidationResult()

        if len(decision.product_name.strip()) < 2:
            result.fail("商品名称过短（至少2个字符）")

        if len(decision.description.strip()) < 5:
            result.fail("商品描述过短（至少5个字符）")

        try:
            ProductCategory(decision.category.value if hasattr(decision.category, 'value') else decision.category)
        except (ValueError, KeyError):
            result.fail(f"无效的商品类目: {decision.category}")

        kb = PRODUCT_KNOWLEDGE_BASE.get(decision.category, {})
        price_ranges = kb.get("price_ranges", {})
        if price_ranges:
            all_min = min(r[0] for r in price_ranges.values())
            all_max = max(r[1] for r in price_ranges.values())
            if decision.listed_price < all_min or decision.listed_price > all_max:
                result.fail(f"定价{decision.listed_price:.0f}元不在该类目允许范围内（{all_min:.0f}-{all_max:.0f}元）")

        if decision.listed_price > 0 and decision.base_price > 0:
            if decision.listed_price < decision.base_price * 0.3:
                result.fail("挂牌价不能低于成本价的30%")
            if decision.listed_price > decision.base_price * 5:
                result.fail("挂牌价不能超过成本价的5倍")

        return result

    def _fill_template(self, template: Tuple[str, str], category: ProductCategory) -> Tuple[str, str]:
        fillers = {
            "ver": random.choice(["13", "14", "15", "14 Pro", "15 Pro Max"]),
            "storage": random.choice(["64GB", "128GB", "256GB", "512GB"]),
            "cond": random.choice(["完好", "9成新", "8成新", "几乎全新"]),
            "battery": str(random.randint(80, 99)),
            "model": random.choice(["Air", "Pro 14寸", "Pro 16寸"]),
            "year": random.choice(["2021", "2022", "2023"]),
            "chip": random.choice(["M1", "M1 Pro", "M2", "M2 Pro"]),
            "ram": random.choice(["8GB", "16GB", "32GB"]),
            "ssd": random.choice(["256GB", "512GB", "1TB"]),
            "conn": random.choice(["WiFi", "WiFi+蜂窝"]),
            "color": random.choice(["黑", "白", "银", "蓝", "绿"]),
            "brand": random.choice(["品牌", "宜家", "无印良品", "优衣库"]),
            "style": random.choice(["北欧", "现代简约", "中式", "日式"]),
            "type": random.choice(["沙发", "餐桌", "书架", "衣柜", "T恤", "外套", "裤子"]),
            "material": random.choice(["布艺", "皮质", "实木", "金属"]),
            "wood": random.choice(["胡桃", "橡木", "松木", "樱桃"]),
            "spec": random.choice(["1.8m", "1.5m", "2.0m"]),
            "size": random.choice(["S", "M", "L", "XL"]),
            "season": random.choice(["春季", "夏季", "秋季", "冬季"]),
            "title": random.choice(["三体全集", "百年孤独", "人类简史", "原则"]),
            "edition": random.choice(["精装版", "平装版", "限量版", "典藏版"]),
            "genre": random.choice(["科幻", "文学", "历史", "经管"]),
            "count": str(random.randint(3, 10)),
            "activity": random.choice(["瑜伽", "跑步", "骑行", "登山"]),
            "items": random.choice(["垫子、哑铃、弹力带", "跑鞋、运动服、水壶"]),
            "feature": random.choice(["带遥控", "智能控制", "静音设计", "节能"]),
            "engine": random.choice(["1.5T", "2.0T", "1.8L", "纯电"]),
            "km": str(random.randint(1, 15)),
            "range": str(random.randint(40, 120)),
            "name": random.choice(["擎天柱", "高达", "奥特曼", "海贼王"]),
        }

        name_template, desc_template = template
        name = name_template
        desc = desc_template

        for key, val in fillers.items():
            name = name.replace("{" + key + "}", val)
            desc = desc.replace("{" + key + "}", val)

        return name, desc

    def _generate_tags(self, category: ProductCategory, name: str,
                       kb: Dict[str, Any]) -> List[str]:
        tags = []

        common = kb.get("common_tags", [])
        tags.extend(random.sample(common, min(3, len(common))))

        brands = kb.get("brand_tags", [])
        if brands:
            tags.append(random.choice(brands))

        name_parts = name.lower().replace("（", " ").replace("）", " ").split()
        tags.extend([p for p in name_parts if len(p) > 1][:3])

        tags.append(category.value)
        tags.append("二手")

        return list(set(tags))[:8]


class PublisherAgentFactory:
    @staticmethod
    def create_publisher(strategy: PublishStrategy = PublishStrategy.MARKET_DRIVEN,
                         personality_type: Optional[PersonalityType] = None,
                         name: Optional[str] = None) -> PublisherAgent:
        if personality_type is None:
            personality_type = random.choice(list(PersonalityType))

        personality = PersonalityFactory.create_personality(personality_type)

        if name is None:
            prefixes = ["智能", "精选", "优品", "好物", "甄选"]
            suffixes = ["铺子", "小店", "商城", "集市", "工坊"]
            name = random.choice(prefixes) + random.choice(suffixes) + str(random.randint(1, 999))

        return PublisherAgent(
            name=name,
            personality=personality,
            publish_strategy=strategy
        )

    @staticmethod
    def create_publishers(count: int = 5) -> List[PublisherAgent]:
        publishers = []
        strategies = list(PublishStrategy)
        for i in range(count):
            strategy = strategies[i % len(strategies)]
            publisher = PublisherAgentFactory.create_publisher(strategy=strategy)
            publishers.append(publisher)
        return publishers
