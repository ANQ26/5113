"""
商品真伪验证模拟
支持多重验证链、验证评分、防伪溯源、可疑举报
"""
import uuid
import asyncio
import logging
import random
import hashlib
from typing import Dict, Any, Optional, List
from datetime import datetime
from enum import Enum
from collections import defaultdict

from config.settings import settings


logger = logging.getLogger(__name__)


class VerificationMethod(str, Enum):
    BARCODE_SCAN = "barcode_scan"
    QR_CODE_VERIFY = "qr_code_verify"
    SERIAL_NUMBER_CHECK = "serial_number_check"
    BRAND_DATABASE = "brand_database"
    EXPERT_REVIEW = "expert_review"
    COMMUNITY_VOTE = "community_vote"
    AI_IMAGE_ANALYSIS = "ai_image_analysis"
    MATERIAL_ANALYSIS = "material_analysis"


class AuthenticityLevel(str, Enum):
    GENUINE = "genuine"
    LIKELY_GENUINE = "likely_genuine"
    UNCERTAIN = "uncertain"
    LIKELY_FAKE = "likely_fake"
    COUNTERFEIT = "counterfeit"


class VerificationResult:
    def __init__(self, product_id: str, product_name: str,
                 method: VerificationMethod, score: float,
                 details: str, confidence: float):
        self.result_id: str = str(uuid.uuid4())
        self.product_id = product_id
        self.product_name = product_name
        self.method = method
        self.score = max(0.0, min(1.0, score))
        self.details = details
        self.confidence = max(0.0, min(1.0, confidence))
        self.timestamp: datetime = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "result_id": self.result_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "method": self.method.value,
            "score": round(self.score, 4),
            "details": self.details,
            "confidence": round(self.confidence, 4),
            "timestamp": self.timestamp.isoformat()
        }


class ProductAuthenticityReport:
    def __init__(self, product_id: str, product_name: str, seller_id: str):
        self.report_id: str = str(uuid.uuid4())
        self.product_id = product_id
        self.product_name = product_name
        self.seller_id = seller_id
        self.verification_results: List[VerificationResult] = []
        self.overall_score: float = 0.0
        self.authenticity_level: AuthenticityLevel = AuthenticityLevel.UNCERTAIN
        self.risk_factors: List[str] = []
        self.verification_chain_hash: str = ""
        self.created_at: datetime = datetime.now()
        self.verified_at: Optional[datetime] = None

    def add_result(self, result: VerificationResult):
        self.verification_results.append(result)
        self._recalculate()

    def _recalculate(self):
        if not self.verification_results:
            return

        weighted_sum = 0.0
        weight_total = 0.0

        method_weights = {
            VerificationMethod.BRAND_DATABASE: 0.25,
            VerificationMethod.EXPERT_REVIEW: 0.20,
            VerificationMethod.SERIAL_NUMBER_CHECK: 0.15,
            VerificationMethod.AI_IMAGE_ANALYSIS: 0.15,
            VerificationMethod.QR_CODE_VERIFY: 0.10,
            VerificationMethod.MATERIAL_ANALYSIS: 0.08,
            VerificationMethod.BARCODE_SCAN: 0.04,
            VerificationMethod.COMMUNITY_VOTE: 0.03,
        }

        for result in self.verification_results:
            weight = method_weights.get(result.method, 0.05)
            effective_weight = weight * result.confidence
            weighted_sum += result.score * effective_weight
            weight_total += effective_weight

        self.overall_score = weighted_sum / max(weight_total, 0.001)

        if self.overall_score >= 0.85:
            self.authenticity_level = AuthenticityLevel.GENUINE
        elif self.overall_score >= 0.70:
            self.authenticity_level = AuthenticityLevel.LIKELY_GENUINE
        elif self.overall_score >= 0.45:
            self.authenticity_level = AuthenticityLevel.UNCERTAIN
        elif self.overall_score >= 0.25:
            self.authenticity_level = AuthenticityLevel.LIKELY_FAKE
        else:
            self.authenticity_level = AuthenticityLevel.COUNTERFEIT

        chain_data = "|".join([
            f"{r.method.value}:{r.score:.4f}:{r.confidence:.4f}"
            for r in self.verification_results
        ])
        self.verification_chain_hash = hashlib.sha256(chain_data.encode()).hexdigest()[:16]

    def finalize(self):
        self._recalculate()
        self.verified_at = datetime.now()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "report_id": self.report_id,
            "product_id": self.product_id,
            "product_name": self.product_name,
            "seller_id": self.seller_id,
            "overall_score": round(self.overall_score, 4),
            "authenticity_level": self.authenticity_level.value,
            "risk_factors": self.risk_factors,
            "verification_results": [r.to_dict() for r in self.verification_results],
            "verification_chain_hash": self.verification_chain_hash,
            "methods_used": len(self.verification_results),
            "created_at": self.created_at.isoformat(),
            "verified_at": self.verified_at.isoformat() if self.verified_at else None
        }

    def generate_detailed_report(self) -> Dict[str, Any]:
        method_verdicts = []
        pass_count = 0
        uncertain_count = 0
        fail_count = 0

        for result in self.verification_results:
            if result.score >= 0.65:
                verdict = "pass"
                pass_count += 1
            elif result.score >= 0.4:
                verdict = "uncertain"
                uncertain_count += 1
            else:
                verdict = "fail"
                fail_count += 1

            method_verdicts.append({
                "method": result.method.value,
                "verdict": verdict,
                "score": round(result.score, 4),
                "confidence": round(result.confidence, 4),
                "reasoning": result.details
            })

        conclusion_map = {
            AuthenticityLevel.GENUINE: "该商品通过多重验证，综合判定为正品。各项指标均表现良好，可放心购买。",
            AuthenticityLevel.LIKELY_GENUINE: "该商品大概率为正品，多数验证环节通过，少数存在轻微差异但在正常范围内。",
            AuthenticityLevel.UNCERTAIN: "该商品真伪尚不确定，部分验证通过但也有异常指标，建议谨慎对待或寻求进一步鉴定。",
            AuthenticityLevel.LIKELY_FAKE: "该商品存在较大仿冒嫌疑，多项验证未通过或结果异常，建议避免购买。",
            AuthenticityLevel.COUNTERFEIT: "该商品被判定为仿冒品，验证结果明确指向假货，强烈建议不要购买。",
        }

        avg_confidence = 0.0
        if self.verification_results:
            avg_confidence = sum(r.confidence for r in self.verification_results) / len(self.verification_results)

        if avg_confidence >= 0.8:
            confidence_explanation = "验证置信度高，采用了多种高可靠性验证方式，结论可信度强。"
        elif avg_confidence >= 0.6:
            confidence_explanation = "验证置信度中等，结论具有参考价值但存在一定不确定性。"
        else:
            confidence_explanation = "验证置信度偏低，部分验证方式可靠性有限，建议补充更多验证手段。"

        if self.overall_score >= 0.7:
            recommendation = "buy"
            recommendation_text = "综合评估建议购买，商品真伪风险较低。"
        elif self.overall_score >= 0.45:
            recommendation = "caution"
            recommendation_text = "建议谨慎，商品存在一定风险，可要求卖家提供更多凭证。"
        else:
            recommendation = "avoid"
            recommendation_text = "建议避免购买，商品仿冒风险较高。"

        return {
            "report_id": self.report_id,
            "product_name": self.product_name,
            "overall_score": round(self.overall_score, 4),
            "authenticity_level": self.authenticity_level.value,
            "conclusion": conclusion_map.get(self.authenticity_level, "无法判定"),
            "method_verdicts": method_verdicts,
            "evidence_summary": {
                "total_methods": len(self.verification_results),
                "pass": pass_count,
                "uncertain": uncertain_count,
                "fail": fail_count
            },
            "confidence": {
                "average": round(avg_confidence, 4),
                "explanation": confidence_explanation
            },
            "risk_factors": self.risk_factors,
            "recommendation": {
                "action": recommendation,
                "text": recommendation_text
            },
            "verification_chain_hash": self.verification_chain_hash
        }


class AuthenticityVerifier:
    def __init__(self):
        self._reports: Dict[str, ProductAuthenticityReport] = {}
        self._product_reports: Dict[str, List[str]] = defaultdict(list)
        self._seller_history: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
            "total_products": 0, "genuine_count": 0, "fake_count": 0, "uncertain_count": 0
        })
        self._lock: asyncio.Lock = asyncio.Lock()

        self._brand_registry: Dict[str, Dict[str, Any]] = {
            "electronics": {
                "genuine_rate": 0.75,
                "common_fakes": ["phone", "earphone", "charger", "tablet", "laptop"],
                "check_points": {
                    "barcode_scan": ["EAN-13编码校验位", "产地前缀与品牌注册地一致性", "包装印刷精度（DPI≥300）"],
                    "qr_code_verify": ["官方防伪平台回调验证", "扫码次数记录（首次/多次）", "溯源链路完整性"],
                    "serial_number_check": ["IMEI/SN号段与出厂批次匹配", "激活状态查询", "保修期起始日期合理性"],
                    "brand_database": ["型号规格参数比对", "出厂固件版本校验", "授权渠道出货记录"],
                    "ai_image_analysis": ["主板芯片丝印清晰度", "PCB走线工艺一致性", "接口模具精度（公差±0.1mm）"],
                    "expert_review": ["拆机内部做工评估", "元器件品牌标识核验", "焊接工艺（回流焊vs手工焊）"],
                    "material_analysis": ["外壳材质光谱分析", "屏幕玻璃硬度测试（莫氏7级）", "金属边框合金成分"],
                    "community_vote": ["用户实拍对比投票", "开箱细节众包鉴别"],
                },
                "typical_price_floor": 0.4,
            },
            "luxury": {
                "genuine_rate": 0.50,
                "common_fakes": ["bag", "watch", "perfume", "wallet", "belt", "sunglasses"],
                "check_points": {
                    "barcode_scan": ["商品条码与防伪标签关联性", "标签热敏打印质量", "编码唯一性验证"],
                    "qr_code_verify": ["品牌官网NFC/RFID芯片认证", "电子保卡绑定状态", "防伪码刮开层完整性"],
                    "serial_number_check": ["内部刻印深度与字体（激光刻印vs冲压）", "序列号与购买凭证交叉验证", "编码规则符合品牌年份惯例"],
                    "brand_database": ["全球出货记录匹配", "限量编号真实性", "授权经销商进货单据"],
                    "ai_image_analysis": ["缝线针脚间距均匀度（正品2.8mm±0.2）", "五金件电镀层光泽与厚度", "Logo字母间距与正品模板偏差"],
                    "expert_review": ["皮质纹理与气味鉴别", "拉链顺滑度与刻字清晰度", "内衬材质与缝制工艺"],
                    "material_analysis": ["皮革纤维横截面显微分析", "五金件XRF成分检测", "胶水/粘合剂成分比对"],
                    "community_vote": ["鉴定社区专家评分", "正品买家实物对比投票"],
                },
                "typical_price_floor": 0.3,
            },
            "sports": {
                "genuine_rate": 0.70,
                "common_fakes": ["shoes", "jersey", "basketball", "racket", "goggles"],
                "check_points": {
                    "barcode_scan": ["鞋盒标签与鞋舌标信息一致性", "UPC码零售系统可查", "产地工厂代码真实性"],
                    "qr_code_verify": ["官方APP扫码验证", "防伪溯源至生产线批次", "物流轨迹与发货地匹配"],
                    "serial_number_check": ["货号+配色+尺码编码规则校验", "生产日期与市场发售时间吻合", "工厂代码与已知代工厂对应"],
                    "brand_database": ["当季款式数据库匹配", "配色方案官方发售记录", "区域限定款渠道验证"],
                    "ai_image_analysis": ["鞋底纹路模具精度", "车缝线走线弧度与张力", "Logo刺绣针数与密度"],
                    "expert_review": ["中底发泡材料弹性测试", "鞋垫胶印清晰度", "整体胶水溢出程度"],
                    "material_analysis": ["鞋面网布纤维成分（尼龙/涤纶比例）", "橡胶大底硬度计测试", "鞋带编织密度"],
                    "community_vote": ["球鞋社区LC投票", "实物UV灯照射对比"],
                },
                "typical_price_floor": 0.35,
            },
            "cosmetics": {
                "genuine_rate": 0.60,
                "common_fakes": ["skincare", "makeup", "perfume", "serum", "mask"],
                "check_points": {
                    "barcode_scan": ["批号与生产日期逻辑校验", "条码国家前缀与品牌原产地一致", "包装印刷色差（ΔE<2）"],
                    "qr_code_verify": ["防伪码官方验证平台查询", "溯源信息含生产线与质检员编号", "开封后首次验证时间记录"],
                    "serial_number_check": ["批号格式符合品牌编码规则", "生产日期与保质期计算合理", "同批次市场流通记录"],
                    "brand_database": ["产品备案信息比对（NMPA/FDA）", "成分表与官方公示一致", "包装规格与正品尺寸公差"],
                    "ai_image_analysis": ["瓶身模具合模线精细度", "印刷字体与正品字库匹配", "瓶盖咬合精度与开合手感"],
                    "expert_review": ["膏体/液体色泽与质地对比", "香味前中后调层次鉴别", "使用触感与吸收速度评估"],
                    "material_analysis": ["成分HPLC色谱分析", "防腐剂/香精浓度对比", "pH值与官方标注偏差"],
                    "community_vote": ["美妆社区真假对比帖", "多人盲测使用感受投票"],
                },
                "typical_price_floor": 0.35,
            },
            "clothing": {
                "genuine_rate": 0.65,
                "common_fakes": ["jacket", "shirt", "dress", "hoodie", "jeans"],
                "check_points": {
                    "barcode_scan": ["吊牌条码与洗标信息交叉验证", "编码格式符合品牌惯例", "价签与官方零售价一致性"],
                    "qr_code_verify": ["NFC芯片写入信息验证", "吊牌防伪码品牌系统查询", "物流追踪与授权仓发货一致"],
                    "serial_number_check": ["款号+季节+尺码编码规则", "剪标/去吊牌痕迹检测", "水洗标生产批次对应"],
                    "brand_database": ["当季款式图库比对", "面料成分与标注吻合", "产地工厂授权清单核查"],
                    "ai_image_analysis": ["领标字体与缝制位置精度", "拉链头刻字清晰度与字体", "纽扣Logo模具细节"],
                    "expert_review": ["面料手感与垂坠度评估", "缝制工艺（锁边/包缝/暗线）", "辅料品质（拉链/纽扣/衬布）"],
                    "material_analysis": ["面料纤维成分红外光谱", "染色牢度测试", "缩水率检测"],
                    "community_vote": ["穿搭社区实物对比", "面料燃烧测试反馈"],
                },
                "typical_price_floor": 0.3,
            },
        }

    async def verify_product(self, product_id: str, product_name: str,
                              seller_id: str, product_category: str = "",
                              claimed_brand: str = "",
                              listed_price: float = 0.0,
                              market_price: float = 0.0,
                              methods: Optional[List[VerificationMethod]] = None) -> ProductAuthenticityReport:
        async with self._lock:
            report = ProductAuthenticityReport(product_id, product_name, seller_id)

            if methods is None:
                methods = [
                    VerificationMethod.BARCODE_SCAN,
                    VerificationMethod.QR_CODE_VERIFY,
                    VerificationMethod.SERIAL_NUMBER_CHECK,
                    VerificationMethod.BRAND_DATABASE,
                    VerificationMethod.AI_IMAGE_ANALYSIS,
                ]

            base_authenticity = random.uniform(0.5, 1.0)

            category_info = self._brand_registry.get(product_category, {})
            category_genuine_rate = category_info.get("genuine_rate", 0.7)

            if claimed_brand and claimed_brand.lower() in [
                f.lower() for f in category_info.get("common_fakes", [])
            ]:
                base_authenticity *= random.uniform(0.4, 0.8)

            base_authenticity *= category_genuine_rate / 0.7

            # 价格异常检测：售价远低于市场价，造假概率上升
            price_floor = category_info.get("typical_price_floor", 0.4)
            if market_price > 0 and listed_price > 0:
                price_ratio = listed_price / market_price
                if price_ratio < price_floor:
                    base_authenticity *= random.uniform(0.3, 0.6)
                elif price_ratio < 0.6:
                    base_authenticity *= random.uniform(0.6, 0.85)

            seller_stats = self._seller_history[seller_id]
            if seller_stats["total_products"] > 0:
                seller_genuine_rate = seller_stats["genuine_count"] / max(1, seller_stats["total_products"])
                base_authenticity = base_authenticity * 0.7 + seller_genuine_rate * 0.3

            base_authenticity = max(0.1, min(0.98, base_authenticity))

            for method in methods:
                result = self._simulate_verification(
                    product_id, product_name, method, base_authenticity, product_category
                )
                report.add_result(result)

            self._analyze_risk_factors(
                report, product_category, claimed_brand, seller_id,
                listed_price, market_price
            )

            report.finalize()

            self._reports[report.report_id] = report
            self._product_reports[product_id].append(report.report_id)

            self._update_seller_history(seller_id, report.authenticity_level)

            logger.info(f"[真伪验证] {product_name}: {report.authenticity_level.value} "
                        f"(综合评分: {report.overall_score:.2f})")
            return report

    def _simulate_verification(self, product_id: str, product_name: str,
                                method: VerificationMethod, base_score: float,
                                category: str) -> VerificationResult:
        noise = random.uniform(-0.15, 0.15)
        score = base_score + noise
        score = max(0.0, min(1.0, score))

        category_info = self._brand_registry.get(category, {})
        check_points = category_info.get("check_points", {})
        method_key = method.value
        points = check_points.get(method_key, [])

        detail = self._generate_evidence_detail(method, score, points, category)
        confidence = self._get_method_confidence(method, score)

        return VerificationResult(
            product_id=product_id,
            product_name=product_name,
            method=method,
            score=score,
            details=detail,
            confidence=confidence
        )

    def _get_method_confidence(self, method: VerificationMethod, score: float) -> float:
        base_confidence = {
            VerificationMethod.BRAND_DATABASE: 0.90,
            VerificationMethod.EXPERT_REVIEW: 0.85,
            VerificationMethod.MATERIAL_ANALYSIS: 0.85,
            VerificationMethod.SERIAL_NUMBER_CHECK: 0.78,
            VerificationMethod.AI_IMAGE_ANALYSIS: 0.80,
            VerificationMethod.QR_CODE_VERIFY: 0.82,
            VerificationMethod.BARCODE_SCAN: 0.70,
            VerificationMethod.COMMUNITY_VOTE: 0.50,
        }.get(method, 0.5)
        # 极端分数增加置信度（结果越明确越可信）
        if score > 0.85 or score < 0.2:
            base_confidence += 0.05
        noise = random.uniform(-0.05, 0.05)
        return max(0.3, min(1.0, base_confidence + noise))

    def _generate_evidence_detail(self, method: VerificationMethod, score: float,
                                   check_points: List[str], category: str) -> str:
        passed = score >= 0.6
        borderline = 0.4 <= score < 0.6

        if method == VerificationMethod.BARCODE_SCAN:
            if not check_points:
                check_points = ["条码格式校验", "编码唯一性", "产地前缀验证"]
            if passed:
                chosen = random.sample(check_points, min(2, len(check_points)))
                return f"条码验证通过。{chosen[0]}正常；{chosen[1] if len(chosen) > 1 else '编码规范'}符合标准。条码清晰可读，与包装信息一致。"
            elif borderline:
                chosen = random.choice(check_points)
                return f"条码扫描存在疑点：{chosen}有偏差，条码印刷质量一般，建议结合其他方式进一步验证。"
            else:
                return f"条码验证异常：编码格式不符合国际标准，校验位计算错误，疑似伪造条码。"

        elif method == VerificationMethod.QR_CODE_VERIFY:
            if not check_points:
                check_points = ["防伪平台回调验证", "扫码记录查询", "溯源链路完整性"]
            if passed:
                chosen = random.sample(check_points, min(2, len(check_points)))
                return f"二维码防伪验证成功。{chosen[0]}确认有效；{chosen[1] if len(chosen) > 1 else '溯源信息'}完整可追溯至生产批次。"
            elif borderline:
                return f"二维码验证结果不明确：平台返回信息不完整，可能为区域限定版或早期批次，溯源链路部分缺失。"
            else:
                chosen = random.choice(check_points)
                return f"二维码验证失败：{chosen}未通过，防伪码已被多次查询或无法识别，高度疑似仿品。"

        elif method == VerificationMethod.SERIAL_NUMBER_CHECK:
            if not check_points:
                check_points = ["序列号数据库匹配", "编码格式校验", "出厂批次验证"]
            if passed:
                chosen = random.sample(check_points, min(2, len(check_points)))
                return f"序列号验证通过。{chosen[0]}确认匹配；{chosen[1] if len(chosen) > 1 else '格式规则'}正确，与品牌官方记录一致。"
            elif borderline:
                return f"序列号查询结果存疑：编码格式正确但数据库中无对应记录，可能为非授权渠道或平行进口商品。"
            else:
                return f"序列号验证失败：号段不在品牌已知出厂范围内，格式规则与正品不符，判定为伪造编号。"

        elif method == VerificationMethod.BRAND_DATABASE:
            if not check_points:
                check_points = ["型号参数比对", "出货记录查询", "授权渠道验证"]
            if passed:
                chosen = random.sample(check_points, min(2, len(check_points)))
                return f"品牌数据库匹配成功。{chosen[0]}一致；{chosen[1] if len(chosen) > 1 else '产品规格'}与官方记录完全吻合，确认为品牌正规出品。"
            elif borderline:
                return f"品牌数据库比对结果不确定：基本参数匹配但部分细节（如批次号或产地代码）存在微小差异，无法完全确认。"
            else:
                chosen = random.choice(check_points)
                return f"品牌数据库未匹配：{chosen}不一致，该型号/配置组合在官方系统中不存在，判断为仿冒产品。"

        elif method == VerificationMethod.AI_IMAGE_ANALYSIS:
            if not check_points:
                check_points = ["外观细节比对", "Logo精度分析", "工艺一致性检测"]
            if passed:
                chosen = random.sample(check_points, min(2, len(check_points)))
                return f"AI图像分析通过（匹配度{score*100:.0f}%）。{chosen[0]}在正常公差范围内；{chosen[1] if len(chosen) > 1 else '整体工艺'}与正品样本库高度吻合。"
            elif borderline:
                chosen = random.choice(check_points)
                return f"AI图像分析存在疑点（匹配度{score*100:.0f}%）：{chosen}与正品存在细微偏差，可能为不同批次或后期改款，需人工复核。"
            else:
                chosen = random.choice(check_points)
                return f"AI图像分析异常（匹配度{score*100:.0f}%）：{chosen}与正品差异明显，模具精度不足、细节粗糙，判断为仿制品。"

        elif method == VerificationMethod.EXPERT_REVIEW:
            if not check_points:
                check_points = ["做工品质评估", "材质鉴别", "工艺细节"]
            if passed:
                chosen = random.sample(check_points, min(2, len(check_points)))
                return f"专家鉴定通过。{chosen[0]}达到正品标准；{chosen[1] if len(chosen) > 1 else '整体品质'}与正品一致，判定为真品。"
            elif borderline:
                chosen = random.choice(check_points)
                return f"专家鉴定存疑：{chosen}表现尚可但未达到正品典型水准，可能为尾货或品控波动品，建议补充其他验证。"
            else:
                chosen = random.choice(check_points)
                return f"专家鉴定未通过：{chosen}明显不达标，做工粗糙，细节处理与正品工艺标准差距显著，判定为仿品。"

        elif method == VerificationMethod.MATERIAL_ANALYSIS:
            if not check_points:
                check_points = ["材质成分检测", "硬度/密度测试", "化学分析"]
            if passed:
                chosen = random.sample(check_points, min(2, len(check_points)))
                return f"材质分析通过。{chosen[0]}符合正品标准；{chosen[1] if len(chosen) > 1 else '材料特性'}指标正常，材料品级与正品一致。"
            elif borderline:
                return f"材质分析结果存疑：主要成分符合但配比存在偏差，可能为同源替代材料或不同产地原料，无法明确判定。"
            else:
                chosen = random.choice(check_points)
                return f"材质分析异常：{chosen}不符合正品标准，检测到低成本替代材料或明显异常成分，判定为仿制品材料。"

        elif method == VerificationMethod.COMMUNITY_VOTE:
            vote_pct = int(score * 100)
            if passed:
                return f"社区鉴别投票：{vote_pct}%的参与者认为是正品。多位有经验的鉴定者给出了正品判断依据（做工细节、包装完整性等）。"
            elif borderline:
                return f"社区鉴别投票意见分歧：{vote_pct}%认为正品，争议集中在外观细节差异上，部分用户认为可能是不同批次导致。"
            else:
                return f"社区鉴别投票：仅{vote_pct}%认为正品，多数用户指出明显仿冒特征（Logo偏差、材质不对、包装粗糙等）。"

        return f"验证结果评分: {score:.2f}"

    def _analyze_risk_factors(self, report: ProductAuthenticityReport,
                               category: str, brand: str, seller_id: str,
                               listed_price: float = 0.0, market_price: float = 0.0):
        risk_factors = []

        category_info = self._brand_registry.get(category, {})
        if category_info:
            common_fakes = category_info.get("common_fakes", [])
            if brand and brand.lower() in [f.lower() for f in common_fakes]:
                risk_factors.append(f"'{brand}'是{category}品类中的高频仿冒商品类型，市面上流通大量仿品")

        if market_price > 0 and listed_price > 0:
            price_ratio = listed_price / market_price
            if price_ratio < 0.3:
                risk_factors.append(
                    f"售价仅为市场价的{price_ratio:.0%}，严重低于正常二手折旧价格，"
                    f"正品以此价格出售的概率极低"
                )
            elif price_ratio < 0.5:
                risk_factors.append(
                    f"售价为市场价的{price_ratio:.0%}，低于该品类正常二手价格区间，"
                    f"需警惕以低价吸引买家的仿冒行为"
                )

        seller_stats = self._seller_history[seller_id]
        if seller_stats["total_products"] > 0:
            fake_rate = seller_stats["fake_count"] / seller_stats["total_products"]
            total = seller_stats["total_products"]
            if fake_rate > 0.5 and total >= 3:
                risk_factors.append(f"该卖家历史{total}件商品中{seller_stats['fake_count']}件被判定为仿品，仿冒率{fake_rate:.0%}，信用极差")
            elif fake_rate > 0.3:
                risk_factors.append(f"该卖家有{fake_rate:.0%}的历史仿冒记录，建议谨慎")

        low_score_results = [r for r in report.verification_results if r.score < 0.5]
        if len(low_score_results) > len(report.verification_results) / 2:
            failed_methods = [r.method.value for r in low_score_results]
            risk_factors.append(f"多项核心验证未通过（{', '.join(failed_methods[:3])}），综合可信度低")

        scores = [r.score for r in report.verification_results]
        if scores and len(scores) >= 3:
            score_range = max(scores) - min(scores)
            if score_range > 0.5:
                high_methods = [r.method.value for r in report.verification_results if r.score > 0.7]
                low_methods = [r.method.value for r in report.verification_results if r.score < 0.4]
                risk_factors.append(
                    f"验证结果一致性不足：{', '.join(high_methods[:2])}通过但{', '.join(low_methods[:2])}异常，"
                    f"可能为高仿品（部分环节做得像但经不起深入检验）"
                )

        report.risk_factors = risk_factors

    def _update_seller_history(self, seller_id: str, level: AuthenticityLevel):
        stats = self._seller_history[seller_id]
        stats["total_products"] += 1
        if level in (AuthenticityLevel.GENUINE, AuthenticityLevel.LIKELY_GENUINE):
            stats["genuine_count"] += 1
        elif level in (AuthenticityLevel.LIKELY_FAKE, AuthenticityLevel.COUNTERFEIT):
            stats["fake_count"] += 1
        else:
            stats["uncertain_count"] += 1

    async def get_product_verification(self, product_id: str) -> Optional[Dict[str, Any]]:
        async with self._lock:
            report_ids = self._product_reports.get(product_id, [])
            if not report_ids:
                return None
            latest_id = report_ids[-1]
            report = self._reports.get(latest_id)
            return report.to_dict() if report else None

    async def get_seller_authenticity_stats(self, seller_id: str) -> Dict[str, Any]:
        async with self._lock:
            stats = dict(self._seller_history[seller_id])
        total = stats.get("total_products", 0)
        if total > 0:
            stats["genuine_rate"] = round(stats["genuine_count"] / total, 4)
            stats["fake_rate"] = round(stats["fake_count"] / total, 4)
        else:
            stats["genuine_rate"] = 0.0
            stats["fake_rate"] = 0.0
        return stats

    async def get_statistics(self) -> Dict[str, Any]:
        async with self._lock:
            total_reports = len(self._reports)

        level_dist = defaultdict(int)
        for report in self._reports.values():
            level_dist[report.authenticity_level.value] += 1

        return {
            "total_verifications": total_reports,
            "authenticity_distribution": dict(level_dist),
            "sellers_tracked": len(self._seller_history)
        }


authenticity_verifier = AuthenticityVerifier()
