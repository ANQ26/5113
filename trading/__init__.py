"""
多模式交易系统
支持议价(Bargaining)、拍卖(Auction)、团购(GroupBuy)三种交易模式
评价口碑体系(Review)、商品真伪验证(Authenticity)
"""
from .bargaining import BargainingSession, BargainingEngine, BargainingStatus
from .auction import AuctionSession, AuctionEngine, AuctionStatus, Bid, AuctionType
from .group_buy import GroupBuySession, GroupBuyEngine, GroupBuyStatus, GroupBuyTier
from .review_system import ReviewSystem, Review, AgentReputation, review_system
from .authenticity import AuthenticityVerifier, AuthenticityLevel, authenticity_verifier

__all__ = [
    'BargainingSession', 'BargainingEngine', 'BargainingStatus',
    'AuctionSession', 'AuctionEngine', 'AuctionStatus', 'Bid', 'AuctionType',
    'GroupBuySession', 'GroupBuyEngine', 'GroupBuyStatus', 'GroupBuyTier',
    'ReviewSystem', 'Review', 'AgentReputation', 'review_system',
    'AuthenticityVerifier', 'AuthenticityLevel', 'authenticity_verifier',
]
