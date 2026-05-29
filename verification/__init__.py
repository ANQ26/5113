"""
商品真伪验证模拟模块
模拟商品认证流程：外观检查、序列号验证、来源追踪、专家鉴定
"""
import uuid
import random
import logging
import hashlib
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from enum import Enum

logger = logging.getLogger(__name__)


class VerificationStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    VERIFIED = "verified"
    SUSPICIOUS = "suspicious"
    COUNTERFEIT = "counterfeit"
    INCONCLUSIVE = "inconclusive"


class VerificationMethod(str, Enum):
    VISUAL_INSPECTION = "visual_inspection"
    SERIAL_NUMBER = "serial_number"
    ORIGIN_TRACKING = "origin_tracking"
    EXPERT_APPRAISAL = "expert_appraisal"
    DOCUMENT_CHECK = "document_check"
    MATERIAL_TEST = "material_test"


class InspectionDetail:
    def __init__(self, method: VerificationMethod, result: str,
                 confidence: float, notes: str = ""):
        self.inspection_id: str = str(uuid.uuid4())
        self.method = method
        self.result = result
        self.confidence = confidence
        self.notes = notes
        self.inspected_at: datetime = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "inspection_id": self.inspection_id,
            "method": self.method.value,
            "result": self.result,
            "confidence": self.confidence,
            "notes": self.notes,
            "inspected_at": self.inspected_at.isoformat()
        }


class VerificationCertificate:
    def __init__(self, product_id: str, product_name: str):
        self.certificate_id: str = str(uuid.uuid4())
        self.product_id = product_id
        self.product_name = product_name
        self.status: VerificationStatus = VerificationStatus.PENDING
        self.overall_confidence: float = 0.0
        self.authenticity_score: float = 0.0
        self.inspections: List[InspectionDetail] = []
        self.risk_factors: List[str] = []
        self.trust_signals: List[str] = []
        self.issued_at: Optional[datetime] = None
        self.valid_until: Optional[datetime] = None
        self.verifier_id: str = "system"
        self.serial_hash: str = ""
        self.blockchain_ref: str = ""
        self.created_at: datetime = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "certificate_id": self.certificate_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "status": self.status.value,
            "overall_confidence": round(self.overall_confidence, 3),
            "authenticity_score": round(self.authenticity_score, 3),
            "inspections": [i.to_dict() for i in self.inspections],
            "risk_factors": self.risk_factors,
            "trust_signals": self.trust_signals,
            "issued_at": self.issued_at.isoformat() if self.issued_at else None,
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
            "serial_hash": self.serial_hash,
            "blockchain_ref": self.blockchain_ref,
            "created_at": self.created_at.isoformat()
        }


BRAND_CHECKPOINTS = {
    "apple": {
        "serial_format": r"^[A-Z0-9]{12}$",
        "common_fakes": ["序列号格式不匹配", "外观做工粗糙", "系统版本异常"],
        "trust_markers": ["官方序列号可查", "iCloud激活锁正常", "官方保修期内"],
    },
    "sony": {
        "serial_format": r"^S[0-9]{8}$",
        "common_fakes": ["标签印刷模糊", "重量不符合规格", "声音频响异常"],
        "trust_markers": ["官方注册可查", "配件包装完整", "防伪标识清晰"],
    },
    "nike": {
        "serial_format": r"^[A-Z]{2}[0-9]{6}$",
        "common_fakes": ["鞋标字体异常", "材质手感不对", "胶水溢出"],
        "trust_markers": ["鞋标信息正确", "材质检测通过", "做工精细"],
    },
    "lego": {
        "serial_format": r"^[0-9]{5,7}$",
        "common_fakes": ["积木咬合力不足", "颜色偏差", "无正版编号"],
        "trust_markers": ["原装编号可查", "积木精度高", "包装防伪完整"],
    },
}

CATEGORY_RISK_FACTORS = {
    "electronics": ["序列号被篡改", "翻新充新", "非原装配件", "功能异常"],
    "clothing": ["面料不符", "做工粗糙", "标签仿造", "色差明显"],
    "vehicles": ["里程表调表", "事故车", "证件不符", "违规改装"],
    "toys": ["材质不安全", "仿品", "缺少防伪标", "做工粗糙"],
    "books": ["盗版翻印", "纸质差异", "缺页少页", "非正版印刷"],
}


class AuthenticityVerifier:
    def __init__(self):
        self._certificates: Dict[str, VerificationCertificate] = {}
        self._product_certs: Dict[str, str] = {}
        self._verification_count: int = 0
        self._authentic_count: int = 0
        self._suspicious_count: int = 0

    def verify_product(self, product_id: str, product_name: str,
                       category: str, listed_price: float,
                       market_price: float, seller_id: str,
                       seller_reputation: float = 0.5,
                       tags: Optional[List[str]] = None,
                       condition: str = "good") -> VerificationCertificate:
        cert = VerificationCertificate(product_id, product_name)
        cert.status = VerificationStatus.IN_PROGRESS

        self._run_visual_inspection(cert, category, condition)
        self._run_serial_check(cert, tags or [])
        self._run_origin_tracking(cert, seller_id, seller_reputation)
        self._run_price_analysis(cert, listed_price, market_price)
        self._run_expert_appraisal(cert, category, tags or [])

        self._calculate_final_score(cert)
        self._issue_certificate(cert)

        self._certificates[cert.certificate_id] = cert
        self._product_certs[product_id] = cert.certificate_id
        self._verification_count += 1

        if cert.status == VerificationStatus.VERIFIED:
            self._authentic_count += 1
        elif cert.status in (VerificationStatus.SUSPICIOUS, VerificationStatus.COUNTERFEIT):
            self._suspicious_count += 1

        logger.info(f"[验证] 商品 {product_name}: {cert.status.value}, "
                   f"可信度={cert.overall_confidence:.2%}, 真实性={cert.authenticity_score:.2%}")

        return cert

    def _run_visual_inspection(self, cert: VerificationCertificate,
                               category: str, condition: str):
        base_confidence = 0.7
        if condition in ("new", "like_new"):
            base_confidence += 0.1
        elif condition == "poor":
            base_confidence -= 0.1

        is_authentic = random.random() < 0.85
        if is_authentic:
            result = "外观检查通过，无明显仿品特征"
            confidence = base_confidence + random.uniform(0.05, 0.2)
            cert.trust_signals.append("外观检查通过")
        else:
            risks = CATEGORY_RISK_FACTORS.get(category, ["外观存疑"])
            result = f"外观存疑: {random.choice(risks)}"
            confidence = base_confidence - random.uniform(0.1, 0.3)
            cert.risk_factors.append("外观检查发现异常")

        cert.inspections.append(InspectionDetail(
            method=VerificationMethod.VISUAL_INSPECTION,
            result=result,
            confidence=max(0.1, min(1.0, confidence)),
            notes=f"品类: {category}, 成色: {condition}"
        ))

    def _run_serial_check(self, cert: VerificationCertificate, tags: List[str]):
        brand = None
        for tag in tags:
            if tag.lower() in BRAND_CHECKPOINTS:
                brand = tag.lower()
                break

        if brand:
            checkpoints = BRAND_CHECKPOINTS[brand]
            serial_valid = random.random() < 0.9

            fake_serial = hashlib.md5(f"{cert.product_id}{datetime.now()}".encode()).hexdigest()[:12].upper()
            cert.serial_hash = fake_serial

            if serial_valid:
                result = f"序列号验证通过 ({fake_serial})"
                confidence = random.uniform(0.8, 0.95)
                cert.trust_signals.append(random.choice(checkpoints["trust_markers"]))
            else:
                result = f"序列号验证异常: {random.choice(checkpoints['common_fakes'])}"
                confidence = random.uniform(0.2, 0.5)
                cert.risk_factors.append("序列号验证未通过")
        else:
            result = "无品牌序列号数据库可查"
            confidence = 0.5

        cert.inspections.append(InspectionDetail(
            method=VerificationMethod.SERIAL_NUMBER,
            result=result,
            confidence=confidence
        ))

    def _run_origin_tracking(self, cert: VerificationCertificate,
                             seller_id: str, seller_reputation: float):
        base_confidence = 0.5 + seller_reputation * 0.3

        has_receipt = random.random() < 0.6
        if has_receipt:
            result = "有购买凭证/来源证明"
            confidence = base_confidence + 0.15
            cert.trust_signals.append("有来源证明")
        else:
            result = "无法追溯商品来源"
            confidence = base_confidence - 0.1
            if seller_reputation < 0.3:
                cert.risk_factors.append("卖家信誉较低且无来源证明")

        cert.inspections.append(InspectionDetail(
            method=VerificationMethod.ORIGIN_TRACKING,
            result=result,
            confidence=max(0.1, min(1.0, confidence)),
            notes=f"卖家信誉: {seller_reputation:.2f}"
        ))

    def _run_price_analysis(self, cert: VerificationCertificate,
                            listed_price: float, market_price: float):
        if market_price <= 0:
            return

        price_ratio = listed_price / market_price

        if price_ratio < 0.4:
            cert.risk_factors.append(f"价格异常偏低(仅市价{price_ratio:.0%})")
            result = f"价格显著低于市价，存在仿品风险"
            confidence = 0.3
        elif price_ratio < 0.6:
            result = f"价格略低于市价，需注意"
            confidence = 0.6
        elif price_ratio <= 1.2:
            result = f"价格在合理范围内"
            confidence = 0.8
            cert.trust_signals.append("定价合理")
        else:
            result = f"价格高于市价，非典型仿品行为"
            confidence = 0.75

        cert.inspections.append(InspectionDetail(
            method=VerificationMethod.DOCUMENT_CHECK,
            result=result,
            confidence=confidence,
            notes=f"标价/市价比: {price_ratio:.2f}"
        ))

    def _run_expert_appraisal(self, cert: VerificationCertificate,
                              category: str, tags: List[str]):
        expertise_confidence = random.uniform(0.7, 0.95)
        is_authentic = random.random() < 0.88

        if is_authentic:
            result = "专家鉴定为正品"
            confidence = expertise_confidence
            cert.trust_signals.append("专家鉴定通过")
        else:
            result = "专家鉴定存疑，建议谨慎"
            confidence = 1.0 - expertise_confidence
            cert.risk_factors.append("专家鉴定存疑")

        cert.inspections.append(InspectionDetail(
            method=VerificationMethod.EXPERT_APPRAISAL,
            result=result,
            confidence=confidence,
            notes=f"品类专家评估"
        ))

    def _calculate_final_score(self, cert: VerificationCertificate):
        if not cert.inspections:
            cert.authenticity_score = 0.5
            cert.overall_confidence = 0.3
            return

        weights = {
            VerificationMethod.VISUAL_INSPECTION: 0.2,
            VerificationMethod.SERIAL_NUMBER: 0.25,
            VerificationMethod.ORIGIN_TRACKING: 0.15,
            VerificationMethod.DOCUMENT_CHECK: 0.15,
            VerificationMethod.EXPERT_APPRAISAL: 0.25,
        }

        total_weight = 0
        weighted_confidence = 0

        for insp in cert.inspections:
            w = weights.get(insp.method, 0.1)
            weighted_confidence += insp.confidence * w
            total_weight += w

        if total_weight > 0:
            cert.authenticity_score = weighted_confidence / total_weight
        else:
            cert.authenticity_score = 0.5

        cert.overall_confidence = min(1.0, total_weight / 1.0)

        risk_penalty = len(cert.risk_factors) * 0.08
        trust_bonus = len(cert.trust_signals) * 0.05
        cert.authenticity_score = max(0.0, min(1.0,
            cert.authenticity_score - risk_penalty + trust_bonus))

    def _issue_certificate(self, cert: VerificationCertificate):
        if cert.authenticity_score >= 0.75:
            cert.status = VerificationStatus.VERIFIED
        elif cert.authenticity_score >= 0.5:
            cert.status = VerificationStatus.INCONCLUSIVE
        elif cert.authenticity_score >= 0.3:
            cert.status = VerificationStatus.SUSPICIOUS
        else:
            cert.status = VerificationStatus.COUNTERFEIT

        cert.issued_at = datetime.now()
        cert.valid_until = cert.issued_at + timedelta(days=30)

        cert.blockchain_ref = hashlib.sha256(
            f"{cert.certificate_id}{cert.product_id}{cert.issued_at}".encode()
        ).hexdigest()[:16]

    def get_certificate(self, product_id: str) -> Optional[VerificationCertificate]:
        cert_id = self._product_certs.get(product_id)
        if cert_id:
            return self._certificates.get(cert_id)
        return None

    def get_verification_summary(self, product_id: str) -> Optional[Dict[str, Any]]:
        cert = self.get_certificate(product_id)
        if cert:
            return cert.to_dict()
        return None

    def is_verified(self, product_id: str) -> bool:
        cert = self.get_certificate(product_id)
        return cert is not None and cert.status == VerificationStatus.VERIFIED

    def get_trust_level(self, product_id: str) -> str:
        cert = self.get_certificate(product_id)
        if not cert:
            return "未验证"
        level_map = {
            VerificationStatus.VERIFIED: "已认证",
            VerificationStatus.INCONCLUSIVE: "待确认",
            VerificationStatus.SUSPICIOUS: "存疑",
            VerificationStatus.COUNTERFEIT: "疑似假冒",
            VerificationStatus.PENDING: "验证中",
            VerificationStatus.IN_PROGRESS: "验证中",
        }
        return level_map.get(cert.status, "未知")

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_verifications": self._verification_count,
            "verified_authentic": self._authentic_count,
            "suspicious_or_fake": self._suspicious_count,
            "authenticity_rate": self._authentic_count / max(1, self._verification_count),
            "active_certificates": len(self._certificates)
        }


authenticity_verifier = AuthenticityVerifier()
