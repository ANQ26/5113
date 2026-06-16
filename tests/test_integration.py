"""
集成测试文件
测试虚拟二手交易市场的核心功能
"""
import pytest
import asyncio
from datetime import datetime

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.personality import PersonalityFactory, PersonalityType, Personality
from agents.base import BaseAgent, AgentState
from agents.buyer import BuyerAgent
from agents.seller import SellerAgent
from agents.factory import AgentFactory

from products.product import Product, ProductCategory, ProductCondition, ProductStatus
from products.manager import product_manager

from matching.scorer import Scorer, ScoreWeights
from matching.matcher import matching_engine, MatchResult

from negotiation.engine import negotiation_engine
from negotiation.context import NegotiationContext, NegotiationStatus
from negotiation.message import NegotiationMessage, MessageType


class TestPersonality:
    def test_personality_creation(self):
        for p_type in PersonalityType:
            personality = PersonalityFactory.create_personality(p_type)
            assert personality.personality_type == p_type
            assert 0.0 <= personality.negotiation_aggressiveness <= 1.0
            assert 0.0 <= personality.compromise_rate <= 1.0
    
    def test_random_personality(self):
        personalities = set()
        for _ in range(20):
            p = PersonalityFactory.random_personality()
            personalities.add(p.personality_type)
        assert len(personalities) > 1
    
    def test_personality_calculate_bid_adjustment(self):
        stingy = PersonalityFactory.create_personality(PersonalityType.STINGY)
        generous = PersonalityFactory.create_personality(PersonalityType.GENEROUS)
        
        base_price = 1000
        
        stingy_adj = stingy.calculate_bid_adjustment(base_price, 1)
        generous_adj = generous.calculate_bid_adjustment(base_price, 1)
        
        assert stingy_adj < 0
        assert generous_adj > 0 or abs(generous_adj) < abs(stingy_adj)
    
    def test_personality_should_compromise(self):
        stingy = PersonalityFactory.create_personality(PersonalityType.STINGY)
        generous = PersonalityFactory.create_personality(PersonalityType.GENEROUS)
        
        for _ in range(10):
            stingy_result = stingy.should_compromise(5, 10)
            generous_result = generous.should_compromise(5, 10)


class TestAgents:
    def test_buyer_agent_creation(self):
        buyer = AgentFactory.create_buyer(
            budget=5000,
            personality_type=PersonalityType.RATIONAL
        )
        
        assert buyer.budget == 5000
        assert buyer.personality.personality_type == PersonalityType.RATIONAL
        assert buyer.state == AgentState.IDLE
    
    def test_seller_agent_creation(self):
        seller = AgentFactory.create_seller(
            listed_price=3000,
            personality_type=PersonalityType.GENEROUS
        )
        
        assert seller.listed_price == 3000
        assert seller.personality.personality_type == PersonalityType.GENEROUS
    
    def test_buyer_price_range(self):
        buyer = AgentFactory.create_buyer(
            budget=10000,
            personality_type=PersonalityType.STINGY,
            target_price=5000
        )
        
        assert buyer.target_price == 5000
        assert buyer.max_acceptable_price <= 5000 * 0.95
        assert buyer.min_acceptable_price >= 5000 * 0.5
    
    def test_seller_price_range(self):
        seller = AgentFactory.create_seller(
            listed_price=5000,
            personality_type=PersonalityType.GENEROUS
        )
        
        assert seller.listed_price == 5000
        assert seller.min_acceptable_price <= 5000 * 0.8
    
    def test_agent_decide_price(self):
        buyer = AgentFactory.create_buyer(
            budget=10000,
            personality_type=PersonalityType.RATIONAL,
            target_price=5000
        )
        
        price1 = buyer.decide_price(5000, 1, 10)
        price5 = buyer.decide_price(5000, 5, 10)
        
        assert price1 > 0
        assert price5 > 0
    
    def test_agent_evaluate_offer(self):
        buyer = AgentFactory.create_buyer(
            budget=10000,
            personality_type=PersonalityType.RATIONAL,
            target_price=5000
        )
        
        product_details = {"base_price": 5000}
        
        assert buyer.evaluate_offer(4500, product_details, 1) is True
        assert buyer.evaluate_offer(10000, product_details, 1) is False


class TestProducts:
    def setup_method(self):
        product_manager.clear_all()
    
    def test_product_creation(self):
        product = product_manager.create_product(
            name="测试手机",
            description="二手测试手机",
            category=ProductCategory.ELECTRONICS,
            base_price=3000,
            listed_price=3500,
            market_price=3500,
            condition=ProductCondition.GOOD
        )
        
        assert product.name == "测试手机"
        assert product.category == ProductCategory.ELECTRONICS
        assert product.status == ProductStatus.AVAILABLE
    
    def test_product_estimated_value(self):
        product = product_manager.create_product(
            name="测试商品",
            description="测试",
            category=ProductCategory.ELECTRONICS,
            base_price=5000,
            listed_price=5000,
            market_price=5000,
            condition=ProductCondition.NEW
        )
        
        value = product.calculate_estimated_value()
        assert value > 0
    
    def test_product_list(self):
        for i in range(5):
            product_manager.create_product(
                name=f"商品{i}",
                description=f"描述{i}",
                category=ProductCategory.ELECTRONICS,
                base_price=1000 * (i + 1),
                listed_price=1200 * (i + 1),
                market_price=1200 * (i + 1)
            )
        
        products = product_manager.list_products()
        assert len(products) == 5
    
    def test_product_search(self):
        product_manager.create_product(
            name="iPhone 13 Pro",
            description="二手iPhone",
            category=ProductCategory.ELECTRONICS,
            base_price=6000,
            listed_price=8000,
            market_price=8000
        )
        
        results = product_manager.search_products("iPhone")
        assert len(results) > 0
    
    def test_product_status_change(self):
        product = product_manager.create_product(
            name="测试商品",
            description="测试",
            category=ProductCategory.OTHER,
            base_price=1000,
            listed_price=1200,
            market_price=1200
        )
        
        assert product.status == ProductStatus.AVAILABLE
        
        product_manager.set_negotiating(product.product_id)
        updated = product_manager.get_product(product.product_id)
        assert updated.status == ProductStatus.NEGOTIATING
        
        product_manager.mark_as_sold(product.product_id, 1100, "buyer_123")
        updated = product_manager.get_product(product.product_id)
        assert updated.status == ProductStatus.SOLD


class TestMatching:
    def setup_method(self):
        product_manager.clear_all()
        
        for i in range(10):
            product_manager.create_product(
                name=f"商品{i}",
                description=f"描述{i}",
                category=ProductCategory.ELECTRONICS,
                base_price=1000 * (i + 1),
                listed_price=1200 * (i + 1),
                market_price=1200 * (i + 1)
            )
    
    def test_scorer_price_score(self):
        scorer = Scorer()
        
        score1 = scorer.calculate_price_score(10000, 5000, 5000)
        score2 = scorer.calculate_price_score(10000, 8000, 10000)
        
        assert 0 <= score1 <= 1
        assert 0 <= score2 <= 1
    
    def test_scorer_personality_compatibility(self):
        scorer = Scorer()
        
        score1 = scorer.calculate_personality_score(
            PersonalityType.STINGY, PersonalityType.GENEROUS
        )
        
        score2 = scorer.calculate_personality_score(
            PersonalityType.STINGY, PersonalityType.STINGY
        )
        
        assert score1 > score2
    
    def test_matching_engine(self):
        matches = matching_engine.find_matches_for_buyer(
            buyer_budget=10000,
            buyer_personality=PersonalityType.RATIONAL,
            min_score=0.1
        )
        
        assert isinstance(matches, list)
        if matches:
            assert isinstance(matches[0], MatchResult)
            assert matches[0].match_score >= 0.1


class TestNegotiation:
    def setup_method(self):
        product_manager.clear_all()
    
    def test_negotiation_context_creation(self):
        product = product_manager.create_product(
            name="测试手机",
            description="二手手机",
            category=ProductCategory.ELECTRONICS,
            base_price=5000,
            listed_price=6000,
            market_price=6000
        )
        
        buyer = AgentFactory.create_buyer(budget=7000, target_price=5500)
        seller = AgentFactory.create_seller(listed_price=6000)
        
        context = negotiation_engine.create_negotiation(
            product=product,
            buyer=buyer,
            seller=seller
        )
        
        assert context.status == NegotiationStatus.PENDING
        assert context.initial_price == 6000
    
    def test_negotiation_message_creation(self):
        msg = NegotiationMessage.create_initial_offer(
            negotiation_id="test_123",
            sender_id="buyer_1",
            sender_role="buyer",
            receiver_id="seller_1",
            content="我出价5000元",
            price=5000
        )
        
        assert msg.message_type == MessageType.INITIAL_OFFER
        assert msg.price == 5000
    
    @pytest.mark.asyncio
    async def test_full_negotiation_flow(self):
        product = product_manager.create_product(
            name="测试商品",
            description="测试",
            category=ProductCategory.ELECTRONICS,
            base_price=3000,
            listed_price=4000,
            market_price=4000
        )
        
        buyer = AgentFactory.create_buyer(
            budget=5000,
            personality_type=PersonalityType.GENEROUS,
            target_price=3500
        )
        
        seller = AgentFactory.create_seller(
            listed_price=4000,
            personality_type=PersonalityType.GENEROUS
        )
        
        context = negotiation_engine.create_negotiation(
            product=product,
            buyer=buyer,
            seller=seller
        )
        
        result = await negotiation_engine.run_negotiation_async(
            context=context,
            buyer=buyer,
            seller=seller,
            product=product
        )
        
        assert result is not None
        assert result.total_rounds >= 1


class TestIntegration:
    def setup_method(self):
        product_manager.clear_all()
    
    @pytest.mark.asyncio
    async def test_full_market_simulation(self):
        for i in range(3):
            product_manager.create_product(
                name=f"商品{i}",
                description=f"描述{i}",
                category=ProductCategory.ELECTRONICS,
                base_price=2000 * (i + 1),
                listed_price=2500 * (i + 1),
                market_price=2500 * (i + 1)
            )
        
        products = product_manager.list_products()
        assert len(products) == 3
        
        for product in products:
            matches = matching_engine.find_matches_for_buyer(
                buyer_budget=10000,
                buyer_personality=PersonalityType.RATIONAL
            )
            
            buyer = AgentFactory.create_buyer(
                budget=product.listed_price * 1.2,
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
            
            result = await negotiation_engine.run_negotiation_async(
                context=context,
                buyer=buyer,
                seller=seller,
                product=product
            )
            
            assert result is not None
        
        stats = product_manager.get_statistics()
        assert stats["total_products"] == 3


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
