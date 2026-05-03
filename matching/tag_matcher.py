"""
多维度商品标签匹配系统
支持基于标签的精准匹配、标签相似度计算和智能标签推荐
"""
from typing import Dict, Any, Optional, List, Tuple, Set
from pydantic import BaseModel, Field
from collections import defaultdict
from datetime import datetime
import threading
import logging
import math
import re

from config.settings import settings


logger = logging.getLogger(__name__)


class TagDimension(str):
    BRAND = "brand"
    MODEL = "model"
    COLOR = "color"
    MATERIAL = "material"
    SIZE = "size"
    CONDITION_DETAIL = "condition_detail"
    AGE = "age"
    FEATURE = "feature"
    USAGE = "usage"
    WARRANTY = "warranty"
    LOCATION = "location"
    STYLE = "style"
    SEASON = "season"
    GENDER = "gender"
    AGE_GROUP = "age_group"
    TECH_SPEC = "tech_spec"
    ORIGIN = "origin"
    CERTIFICATION = "certification"
    BUNDLE = "bundle"
    OTHER = "other"


class TagWeight:
    DIMENSION_WEIGHTS = {
        TagDimension.BRAND: 0.20,
        TagDimension.MODEL: 0.18,
        TagDimension.CONDITION_DETAIL: 0.12,
        TagDimension.MATERIAL: 0.08,
        TagDimension.COLOR: 0.06,
        TagDimension.SIZE: 0.06,
        TagDimension.FEATURE: 0.08,
        TagDimension.TECH_SPEC: 0.10,
        TagDimension.STYLE: 0.04,
        TagDimension.USAGE: 0.03,
        TagDimension.WARRANTY: 0.02,
        TagDimension.LOCATION: 0.01,
        TagDimension.SEASON: 0.01,
        TagDimension.GENDER: 0.01,
    }
    
    DEFAULT_DIMENSION_WEIGHT = 0.02


class TagInfo(BaseModel):
    tag_text: str
    dimension: TagDimension = TagDimension.OTHER
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    is_required: bool = False
    is_negative: bool = False
    
    synonyms: List[str] = Field(default_factory=list)
    related_tags: List[str] = Field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "tag_text": self.tag_text,
            "dimension": self.dimension,
            "importance": self.importance,
            "is_required": self.is_required,
            "is_negative": self.is_negative,
            "synonyms": self.synonyms,
            "related_tags": self.related_tags
        }


class TagMatchResult(BaseModel):
    tag: TagInfo
    matched: bool
    match_score: float = Field(ge=0.0, le=1.0)
    matched_by: Optional[str] = None
    match_type: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "tag": self.tag.to_dict(),
            "matched": self.matched,
            "match_score": round(self.match_score, 4),
            "matched_by": self.matched_by,
            "match_type": self.match_type
        }


class MultiTagMatchResult(BaseModel):
    product_id: str
    overall_match_score: float = Field(ge=0.0, le=1.0)
    
    tag_matches: List[TagMatchResult] = Field(default_factory=list)
    
    required_tags_matched: int = 0
    required_tags_total: int = 0
    
    preferred_tags_matched: int = 0
    preferred_tags_total: int = 0
    
    dimension_scores: Dict[str, float] = Field(default_factory=dict)
    
    def get_required_match_rate(self) -> float:
        if self.required_tags_total == 0:
            return 1.0
        return self.required_tags_matched / self.required_tags_total
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "product_id": self.product_id,
            "overall_match_score": round(self.overall_match_score, 4),
            "tag_matches": [m.to_dict() for m in self.tag_matches],
            "required_tags_matched": self.required_tags_matched,
            "required_tags_total": self.required_tags_total,
            "required_match_rate": round(self.get_required_match_rate(), 4),
            "preferred_tags_matched": self.preferred_tags_matched,
            "preferred_tags_total": self.preferred_tags_total,
            "dimension_scores": {k: round(v, 4) for k, v in self.dimension_scores.items()}
        }


class TagOntology:
    def __init__(self):
        self._tag_synonyms: Dict[str, List[str]] = defaultdict(list)
        self._tag_related: Dict[str, List[str]] = defaultdict(list)
        self._tag_hierarchy: Dict[str, List[str]] = defaultdict(list)
        self._tag_dimension_map: Dict[str, TagDimension] = {}
        
        self._build_default_ontology()
    
    def _build_default_ontology(self):
        electronics_brands = {
            "apple": ["iphone", "macbook", "ipad", "apple watch"],
            "samsung": ["galaxy", "samsung galaxy"],
            "huawei": [],
            "xiaomi": ["mi"],
            "sony": ["playstation"],
            "dell": [],
            "hp": [],
            "lenovo": [],
            "asus": [],
        }
        
        for brand, models in electronics_brands.items():
            self._tag_synonyms[brand] = models
            self._tag_dimension_map[brand] = TagDimension.BRAND
            for model in models:
                self._tag_hierarchy[model].append(brand)
                self._tag_dimension_map[model] = TagDimension.MODEL
        
        colors = ["black", "white", "silver", "gold", "rose gold", "blue", "red", "green", "gray", "pink"]
        for color in colors:
            self._tag_dimension_map[color] = TagDimension.COLOR
        
        conditions = ["like new", "excellent", "good", "fair", "broken", "for parts"]
        for cond in conditions:
            self._tag_dimension_map[cond] = TagDimension.CONDITION_DETAIL
        
        materials = ["plastic", "metal", "wood", "leather", "fabric", "glass", "aluminum", "stainless steel"]
        for material in materials:
            self._tag_dimension_map[material] = TagDimension.MATERIAL
        
        features = ["wifi", "bluetooth", "wireless", "waterproof", "touchscreen", "camera", "gps", "usb-c"]
        for feature in features:
            self._tag_dimension_map[feature] = TagDimension.FEATURE
        
        self._tag_related["iphone"] = ["apple", "smartphone", "mobile"]
        self._tag_related["macbook"] = ["apple", "laptop", "notebook"]
        self._tag_related["galaxy"] = ["samsung", "smartphone"]
    
    def get_synonyms(self, tag: str) -> List[str]:
        tag_lower = tag.lower().strip()
        return self._tag_synonyms.get(tag_lower, [])
    
    def get_related(self, tag: str) -> List[str]:
        tag_lower = tag.lower().strip()
        return self._tag_related.get(tag_lower, [])
    
    def get_dimension(self, tag: str) -> TagDimension:
        tag_lower = tag.lower().strip()
        return self._tag_dimension_map.get(tag_lower, TagDimension.OTHER)
    
    def is_synonym(self, tag1: str, tag2: str) -> bool:
        tag1_lower = tag1.lower().strip()
        tag2_lower = tag2.lower().strip()
        
        if tag1_lower == tag2_lower:
            return True
        
        synonyms1 = self.get_synonyms(tag1_lower)
        if tag2_lower in synonyms1:
            return True
        
        synonyms2 = self.get_synonyms(tag2_lower)
        if tag1_lower in synonyms2:
            return True
        
        return False
    
    def calculate_tag_similarity(self, tag1: str, tag2: str) -> float:
        if self.is_synonym(tag1, tag2):
            return 1.0
        
        tag1_lower = tag1.lower().strip()
        tag2_lower = tag2.lower().strip()
        
        related1 = self.get_related(tag1_lower)
        related2 = self.get_related(tag2_lower)
        
        if tag2_lower in related1 or tag1_lower in related2:
            return 0.7
        
        common = set(related1) & set(related2)
        if common:
            return 0.4
        
        max_len = max(len(tag1_lower), len(tag2_lower))
        if max_len == 0:
            return 0.0
        
        distance = self._levenshtein_distance(tag1_lower, tag2_lower)
        similarity = 1.0 - (distance / max_len)
        
        if similarity > 0.8:
            return 0.6
        elif similarity > 0.6:
            return 0.3
        
        return 0.0
    
    def _levenshtein_distance(self, s1: str, s2: str) -> int:
        if len(s1) < len(s2):
            return self._levenshtein_distance(s2, s1)
        
        if len(s2) == 0:
            return len(s1)
        
        previous_row = list(range(len(s2) + 1))
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row
        
        return previous_row[-1]


class TagMatcher:
    def __init__(self):
        self._ontology = TagOntology()
        self._tag_cooccurrence: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self._tag_popularity: Dict[str, int] = defaultdict(int)
        self._lock = threading.RLock()
    
    def parse_tags_from_text(self, text: str) -> List[TagInfo]:
        if not text:
            return []
        
        tags = []
        seen = set()
        
        words = re.findall(r'\b[\w\-]+\b', text.lower())
        phrases = self._extract_phrases(text.lower())
        
        all_terms = phrases + words
        
        for term in all_terms:
            term = term.strip()
            if len(term) < 2 or term in seen:
                continue
            
            seen.add(term)
            
            dimension = self._ontology.get_dimension(term)
            importance = self._calculate_importance(term, text)
            
            synonyms = self._ontology.get_synonyms(term)
            related = self._ontology.get_related(term)
            
            tag = TagInfo(
                tag_text=term,
                dimension=dimension,
                importance=importance,
                synonyms=synonyms,
                related_tags=related
            )
            tags.append(tag)
        
        return tags
    
    def _extract_phrases(self, text: str) -> List[str]:
        phrases = []
        
        patterns = [
            r'\b(like new|for parts|touch screen|usb-c|wifi 6)\b',
            r'\b(samsung galaxy|apple watch|mac book|play station)\b',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            phrases.extend([m.lower() for m in matches])
        
        return phrases
    
    def _calculate_importance(self, term: str, context: str) -> float:
        term_lower = term.lower()
        
        dimension = self._ontology.get_dimension(term_lower)
        base_importance = TagWeight.DIMENSION_WEIGHTS.get(dimension, TagWeight.DEFAULT_DIMENSION_WEIGHT)
        
        position = context.lower().find(term_lower)
        if position < 50:
            position_factor = 1.2
        elif position < 200:
            position_factor = 1.0
        else:
            position_factor = 0.8
        
        context_lower = context.lower()
        emphasis_words = ["brand new", "authentic", "original", "genuine", "limited"]
        emphasis_factor = 1.0
        for ew in emphasis_words:
            if ew in context_lower:
                idx = context_lower.find(ew)
                term_idx = context_lower.find(term_lower)
                if abs(idx - term_idx) < 50:
                    emphasis_factor = 1.3
                    break
        
        importance = base_importance * position_factor * emphasis_factor
        
        return min(1.0, max(0.1, importance))
    
    def match_tags(self,
                   buyer_tags: List[TagInfo],
                   product_tags: List[str],
                   product_id: str) -> MultiTagMatchResult:
        
        tag_matches: List[TagMatchResult] = []
        required_matched = 0
        required_total = 0
        preferred_matched = 0
        preferred_total = 0
        
        product_tag_set = set(t.lower().strip() for t in product_tags)
        
        dimension_scores: Dict[str, List[float]] = defaultdict(list)
        
        for buyer_tag in buyer_tags:
            max_score = 0.0
            matched_tag = None
            match_type = None
            
            if buyer_tag.is_required:
                required_total += 1
            else:
                preferred_total += 1
            
            tag_lower = buyer_tag.tag_text.lower()
            
            if tag_lower in product_tag_set:
                max_score = 1.0
                matched_tag = tag_lower
                match_type = "exact"
            else:
                for product_tag in product_tag_set:
                    similarity = self._ontology.calculate_tag_similarity(tag_lower, product_tag)
                    if similarity > max_score:
                        max_score = similarity
                        matched_tag = product_tag
                        if similarity >= 0.9:
                            match_type = "synonym"
                        elif similarity >= 0.6:
                            match_type = "related"
                        else:
                            match_type = "partial"
            
            is_matched = max_score >= 0.5
            
            if is_matched:
                if buyer_tag.is_required:
                    required_matched += 1
                else:
                    preferred_matched += 1
                
                with self._lock:
                    if matched_tag:
                        self._tag_cooccurrence[tag_lower][matched_tag] += 1
                        self._tag_popularity[tag_lower] += 1
            
            tag_match = TagMatchResult(
                tag=buyer_tag,
                matched=is_matched,
                match_score=max_score,
                matched_by=matched_tag,
                match_type=match_type
            )
            tag_matches.append(tag_match)
            
            dimension = buyer_tag.dimension
            dimension_scores[dimension].append(max_score * buyer_tag.importance)
        
        overall_score = self._calculate_overall_score(
            tag_matches,
            required_matched,
            required_total
        )
        
        dimension_avg_scores = {}
        for dim, scores in dimension_scores.items():
            if scores:
                dimension_avg_scores[dim] = sum(scores) / len(scores)
            else:
                dimension_avg_scores[dim] = 0.0
        
        return MultiTagMatchResult(
            product_id=product_id,
            overall_match_score=overall_score,
            tag_matches=tag_matches,
            required_tags_matched=required_matched,
            required_tags_total=required_total,
            preferred_tags_matched=preferred_matched,
            preferred_tags_total=preferred_total,
            dimension_scores=dimension_avg_scores
        )
    
    def _calculate_overall_score(self,
                                  tag_matches: List[TagMatchResult],
                                  required_matched: int,
                                  required_total: int) -> float:
        if not tag_matches:
            return 0.5
        
        if required_total > 0:
            required_rate = required_matched / required_total
            if required_rate < 1.0:
                return required_rate * 0.5
        
        weighted_sum = 0.0
        total_weight = 0.0
        
        for match in tag_matches:
            weight = TagWeight.DIMENSION_WEIGHTS.get(
                match.tag.dimension,
                TagWeight.DEFAULT_DIMENSION_WEIGHT
            )
            weight *= match.tag.importance
            
            if match.tag.is_required:
                weight *= 1.5
            
            weighted_sum += match.match_score * weight
            total_weight += weight
        
        if total_weight > 0:
            base_score = weighted_sum / total_weight
        else:
            base_score = 0.5
        
        required_bonus = 0.0
        if required_total > 0 and required_matched == required_total:
            required_bonus = 0.15
        
        return min(1.0, base_score + required_bonus)
    
    def build_buyer_tags_from_preferences(self,
                                           budget: float,
                                           preferred_categories: List[str] = None,
                                           preferred_brands: List[str] = None,
                                           min_condition: str = None,
                                           required_features: List[str] = None,
                                           excluded_features: List[str] = None) -> List[TagInfo]:
        
        tags: List[TagInfo] = []
        
        if preferred_brands:
            for brand in preferred_brands:
                tags.append(TagInfo(
                    tag_text=brand.lower(),
                    dimension=TagDimension.BRAND,
                    importance=0.9,
                    is_required=False
                ))
        
        if min_condition:
            condition_map = {
                'new': 'new',
                'like_new': 'like new',
                'good': 'good',
                'fair': 'fair',
                'poor': 'poor'
            }
            cond_text = condition_map.get(min_condition, min_condition)
            tags.append(TagInfo(
                tag_text=cond_text,
                dimension=TagDimension.CONDITION_DETAIL,
                importance=0.7,
                is_required=False
            ))
        
        if required_features:
            for feature in required_features:
                tags.append(TagInfo(
                    tag_text=feature.lower(),
                    dimension=TagDimension.FEATURE,
                    importance=0.8,
                    is_required=True
                ))
        
        if excluded_features:
            for feature in excluded_features:
                tags.append(TagInfo(
                    tag_text=feature.lower(),
                    dimension=TagDimension.FEATURE,
                    importance=0.7,
                    is_required=False,
                    is_negative=True
                ))
        
        return tags
    
    def get_tag_recommendations(self,
                                 product_tags: List[str],
                                 top_n: int = 5) -> List[Dict[str, Any]]:
        
        recommendations = []
        
        with self._lock:
            cooccurrence = self._tag_cooccurrence.copy()
            popularity = self._tag_popularity.copy()
        
        candidate_scores: Dict[str, float] = defaultdict(float)
        
        for product_tag in product_tags:
            product_tag_lower = product_tag.lower()
            
            related = cooccurrence.get(product_tag_lower, {})
            for related_tag, count in related.items():
                if related_tag in product_tags:
                    continue
                
                pop = popularity.get(related_tag, 1)
                score = count / max(pop, 1)
                candidate_scores[related_tag] += score
        
        sorted_candidates = sorted(
            candidate_scores.items(),
            key=lambda x: x[1],
            reverse=True
        )
        
        for tag, score in sorted_candidates[:top_n]:
            dimension = self._ontology.get_dimension(tag)
            recommendations.append({
                "tag": tag,
                "dimension": dimension,
                "confidence": round(score, 4)
            })
        
        return recommendations


class EnhancedMatchingEngine:
    def __init__(self):
        self._tag_matcher = TagMatcher()
        self._lock = threading.RLock()
        
        self._product_tag_cache: Dict[str, List[str]] = {}
    
    def extract_product_tags(self,
                              product_name: str,
                              product_description: str,
                              product_category: str,
                              existing_tags: List[str] = None) -> List[str]:
        
        cache_key = f"{product_name}:{product_category}"
        
        with self._lock:
            if cache_key in self._product_tag_cache:
                cached = self._product_tag_cache[cache_key]
                if existing_tags:
                    return list(set(cached + existing_tags))
                return cached
        
        combined_text = f"{product_name} {product_description}"
        
        extracted_tags = self._tag_matcher.parse_tags_from_text(combined_text)
        
        tag_texts = [t.tag_text for t in extracted_tags]
        
        if existing_tags:
            tag_texts = list(set(tag_texts + existing_tags))
        
        with self._lock:
            self._product_tag_cache[cache_key] = tag_texts
        
        return tag_texts
    
    def match_with_tags(self,
                        buyer_preference_tags: List[TagInfo],
                        product_tags: List[str],
                        product_id: str,
                        base_match_score: float = 0.5) -> Tuple[float, MultiTagMatchResult]:
        
        tag_match_result = self._tag_matcher.match_tags(
            buyer_tags=buyer_preference_tags,
            product_tags=product_tags,
            product_id=product_id
        )
        
        required_rate = tag_match_result.get_required_match_rate()
        
        if required_rate < 1.0:
            final_score = base_match_score * required_rate * 0.5
        else:
            tag_bonus = tag_match_result.overall_match_score * 0.3
            final_score = base_match_score * 0.7 + tag_bonus
        
        final_score = min(1.0, max(0.0, final_score))
        
        return final_score, tag_match_result
    
    def get_tag_matcher(self) -> TagMatcher:
        return self._tag_matcher


enhanced_matching_engine = EnhancedMatchingEngine()
