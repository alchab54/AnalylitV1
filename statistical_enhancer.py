#!/usr/bin/env python3

"""
🔢 Enrichissement statistique avancé avec métriques contextuelles et données PRISMA
Extraction complète pour diagrammes PRISMA et préparation méta-analyse JBI
"""

import re, json, logging
from typing import List, Optional, Dict, Any, Tuple
import pandas as pd
import numpy as np
from dataclasses import dataclass, asdict
from pathlib import Path
import math

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class AdvancedStatisticalMetrics:
    # Métriques de base existantes
    sample_size: Optional[int] = None
    mean_age: Optional[float] = None
    std_age: Optional[float] = None
    female_pct: Optional[float] = None
    p_values: List[float] = None
    cohen_d: List[float] = None
    correlation_r: List[float] = None
    ci95: List[str] = None
    follow_up: Optional[str] = None
    completion_rate: Optional[float] = None
    
    # Nouvelles métriques contextuelles
    methodological_complexity: Optional[float] = None
    alliance_quality_score: Optional[float] = None
    geographic_diversity: Optional[int] = None
    instrument_count: Optional[int] = None
    rigor_score: Optional[float] = None
    
    # **NOUVELLES MÉTRIQUES PRISMA**
    participants_identified: Optional[int] = None
    participants_screened: Optional[int] = None
    participants_excluded_screening: Optional[int] = None
    exclusion_reasons_screening: List[str] = None
    participants_eligible: Optional[int] = None
    participants_excluded_eligibility: Optional[int] = None
    exclusion_reasons_eligibility: List[str] = None
    participants_included: Optional[int] = None
    dropout_count: Optional[int] = None
    dropout_reasons: List[str] = None
    
    # **NOUVELLES MÉTRIQUES MÉTA-ANALYSE JBI**
    effect_size_smd: Optional[float] = None  # Standardized Mean Difference
    effect_size_or: Optional[float] = None   # Odds Ratio
    effect_size_rr: Optional[float] = None   # Risk Ratio
    confidence_interval_lower: Optional[float] = None
    confidence_interval_upper: Optional[float] = None
    heterogeneity_i2: Optional[float] = None  # I² statistic
    heterogeneity_q: Optional[float] = None   # Q statistic
    heterogeneity_tau2: Optional[float] = None  # Tau² statistic
    heterogeneity_p_value: Optional[float] = None
    between_study_variance: Optional[float] = None
    
    # Métriques de qualité d'étude
    study_quality_score: Optional[float] = None
    bias_risk_overall: Optional[str] = None
    bias_risk_selection: Optional[str] = None
    bias_risk_performance: Optional[str] = None
    bias_risk_detection: Optional[str] = None
    bias_risk_attrition: Optional[str] = None
    bias_risk_reporting: Optional[str] = None

class AdvancedStatisticalExtractor:
    def __init__(self):
        self.patterns = {
            # Patterns existants améliorés
            "sample_size": [r"\b[Nn]\s*[:=]?\s*(\d+)\b", r"échantillon de (\d+)", r"participants?: (\d+)"],
            "age": r"âge (?:moyen|average)[:=]?\s*(\d+(?:\.\d+)?)\s*(?:±|\+/-)\s*(\d+(?:\.\d+)?)?",
            "female_pct": [r"(\d+(?:\.\d+)?)%\s*(?:femmes|women)", r"sexe.*?(\d+(?:\.\d+)?)%.*?f[ée]minin"],
            "p_values": r"[Pp][-\s]*[:=]?\s*(0?\.\d+(?:e[-+]?\d+)?|\d*\.\d+)",
            "cohen_d": r"[Dd][-\s]*[:=]?\s*(-?\d+\.\d+)",
            "correlation_r": r"[Rr][-\s]*[:=]?\s*(-?\d+\.\d+)",
            "ci95": r"(?:IC|CI)\s*95%[:=]?\s*\[?(\d+\.\d+)[,–-](\d+\.\d+)\]?",
            "follow_up": r"suivi (?:de )?(\d+)\s*(?:semaines|mois|jours)",
            "completion": r"taux (?:de )?(?:compl[eé]tion|adhésion)[:=]?\s*(\d+(?:\.\d+)?)%",
            
            # Nouveaux patterns pour complexité méthodologique
            "randomized": r"\b(?:randomis[ée]|randomized|RCT)\b",
            "controlled": r"\b(?:contrôl[ée]|controlled)\b",
            "double_blind": r"\b(?:double[- ]aveugle|double[- ]blind)\b",
            "multisite": r"\b(?:multi[- ]?site|multicentrique)\b",
            "longitudinal": r"\b(?:longitudinal|prospectif)\b",
            
            # **NOUVEAUX PATTERNS PRISMA**
            "participants_flow": {
                "identified": r"(?:identified|identifi[ée]s?).*?[Nn]\s*[:=]?\s*(\d+)",
                "screened": r"(?:screened|cribl[ée]s?).*?[Nn]\s*[:=]?\s*(\d+)",
                "excluded_screening": r"(?:excluded.*?screening|exclus.*?criblage).*?[Nn]\s*[:=]?\s*(\d+)",
                "eligible": r"(?:eligible|éligibles?).*?[Nn]\s*[:=]?\s*(\d+)",
                "excluded_eligibility": r"(?:excluded.*?eligibility|exclus.*?éligibilité).*?[Nn]\s*[:=]?\s*(\d+)",
                "included": r"(?:included|inclus[es]?).*?[Nn]\s*[:=]?\s*(\d+)",
                "dropout": r"(?:dropout|abandon|attrition).*?[Nn]\s*[:=]?\s*(\d+)"
            },
            
            "exclusion_reasons": {
                "screening": [
                    r"(?:duplicate|doublon)",
                    r"(?:irrelevant|non[- ]pertinent)",
                    r"(?:wrong population|population incorrecte)",
                    r"(?:wrong study type|type d['''']étude incorrect)"
                ],
                "eligibility": [
                    r"(?:no control group|pas de groupe contrôle)",
                    r"(?:insufficient data|données insuffisantes)",
                    r"(?:wrong outcome|résultat incorrect)",
                    r"(?:wrong intervention|intervention incorrecte)"
                ],
                "dropout": [
                    r"(?:lost to follow[- ]up|perdu au suivi)",
                    r"(?:adverse event|événement indésirable)",
                    r"(?:withdrawal|retrait)",
                    r"(?:non[- ]compliance|non[- ]adhésion)"
                ]
            },
            
            # **NOUVEAUX PATTERNS MÉTA-ANALYSE**
            "effect_sizes": {
                "smd": r"(?:SMD|standardized mean difference)[:=]?\s*(-?\d+\.\d+)",
                "cohens_d": r"(?:Cohen['''']s?\s*d|effect size)[:=]?\s*(-?\d+\.\d+)",
                "odds_ratio": r"(?:OR|odds ratio)[:=]?\s*(\d+\.\d+)",
                "risk_ratio": r"(?:RR|risk ratio)[:=]?\s*(\d+\.\d+)",
                "mean_difference": r"(?:MD|mean difference)[:=]?\s*(-?\d+\.\d+)"
            },
            
            "heterogeneity": {
                "i2": r"I[²2]\s*[:=]?\s*(\d+(?:\.\d+)?)%?",
                "q_statistic": r"Q\s*[:=]?\s*(\d+(?:\.\d+)?)",
                "tau2": r"(?:Tau[²2]|τ[²2])\s*[:=]?\s*(\d+(?:\.\d+)?)",
                "heterogeneity_p": r"heterogeneity.*?[Pp]\s*[:=]?\s*(0?\.\d+)"
            },
            
            # Patterns pour qualité d'étude et biais
            "quality_assessment": {
                "jadad_score": r"(?:Jadad|quality score)[:=]?\s*(\d+(?:\.\d+)?)",
                "risk_of_bias": r"(?:risk of bias|risque de biais).*?(low|high|unclear|faible|élevé|incertain)",
                "cochrane_rob": r"Cochrane.*?risk.*?bias.*?(low|high|unclear)"
            },
            
            "bias_domains": {
                "selection": r"selection bias.*?(low|high|unclear)",
                "performance": r"performance bias.*?(low|high|unclear)",
                "detection": r"detection bias.*?(low|high|unclear)",
                "attrition": r"attrition bias.*?(low|high|unclear)",
                "reporting": r"reporting bias.*?(low|high|unclear)"
            }
        }

    def extract(self, text: str) -> AdvancedStatisticalMetrics:
        m = AdvancedStatisticalMetrics()
        
        # Extraction de base (existante)
        self._extract_basic_metrics(text, m)
        
        # Nouvelles extractions avancées
        m.methodological_complexity = self._compute_methodological_complexity(text)
        m.alliance_quality_score = self._compute_alliance_quality(text)
        m.geographic_diversity = self._compute_geographic_diversity(text)
        m.instrument_count = self._count_instruments(text)
        m.rigor_score = self._compute_rigor_score(text)
        
        # **NOUVELLES EXTRACTIONS PRISMA**
        self._extract_prisma_flow_data(text, m)
        
        # **NOUVELLES EXTRACTIONS MÉTA-ANALYSE**
        self._extract_meta_analysis_data(text, m)
        
        # **EXTRACTION QUALITÉ D'ÉTUDE**
        self._extract_study_quality(text, m)
        
        return m

    def _extract_basic_metrics(self, text: str, metrics: AdvancedStatisticalMetrics):
        """Extraction des métriques de base existantes."""
        # Sample size
        for pat in self.patterns["sample_size"]:
            r = re.search(pat, text, re.IGNORECASE)
            if r:
                metrics.sample_size = int(r.group(1))
                break
        
        # Age
        r = re.search(self.patterns["age"], text, re.IGNORECASE)
        if r:
            metrics.mean_age = float(r.group(1))
            if r.lastindex and r.lastindex >= 2:
                metrics.std_age = float(r.group(2))
        
        # Female percentage
        for pat in self.patterns["female_pct"]:
            r = re.search(pat, text, re.IGNORECASE)
            if r:
                metrics.female_pct = float(r.group(1))
                break
        
        # Statistical data
        metrics.p_values = [float(v) for v in re.findall(self.patterns["p_values"], text, re.IGNORECASE)]
        metrics.cohen_d = [float(v) for v in re.findall(self.patterns["cohen_d"], text)]
        metrics.correlation_r = [float(v) for v in re.findall(self.patterns["correlation_r"], text)]
        
        # Confidence intervals
        ci_matches = re.findall(self.patterns["ci95"], text, re.IGNORECASE)
        metrics.ci95 = [f"[{a},{b}]" for a, b in ci_matches]
        
        # Follow-up
        r = re.search(self.patterns["follow_up"], text, re.IGNORECASE)
        if r: 
            metrics.follow_up = r.group(0)
        
        # Completion rate
        r = re.search(self.patterns["completion"], text, re.IGNORECASE)
        if r: 
            metrics.completion_rate = float(r.group(1))

    def _extract_prisma_flow_data(self, text: str, metrics: AdvancedStatisticalMetrics):
        """**NOUVELLE MÉTHODE**: Extraction des données de flux PRISMA."""
        flow_patterns = self.patterns["participants_flow"]
        
        # Extraction des nombres de participants à chaque étape
        for stage, pattern in flow_patterns.items():
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                value = int(matches[-1])  # Prendre la dernière valeur trouvée
                
                if stage == "identified":
                    metrics.participants_identified = value
                elif stage == "screened":
                    metrics.participants_screened = value
                elif stage == "excluded_screening":
                    metrics.participants_excluded_screening = value
                elif stage == "eligible":
                    metrics.participants_eligible = value
                elif stage == "excluded_eligibility":
                    metrics.participants_excluded_eligibility = value
                elif stage == "included":
                    metrics.participants_included = value
                elif stage == "dropout":
                    metrics.dropout_count = value
        
        # Extraction des raisons d'exclusion
        exclusion_patterns = self.patterns["exclusion_reasons"]
        
        # Raisons d'exclusion lors du criblage
        screening_reasons = []
        for reason_pattern in exclusion_patterns["screening"]:
            if re.search(reason_pattern, text, re.IGNORECASE):
                screening_reasons.append(reason_pattern.split('|')[-1])
        metrics.exclusion_reasons_screening = screening_reasons
        
        # Raisons d'exclusion lors de l'éligibilité
        eligibility_reasons = []
        for reason_pattern in exclusion_patterns["eligibility"]:
            if re.search(reason_pattern, text, re.IGNORECASE):
                eligibility_reasons.append(reason_pattern.split('|')[-1])
        metrics.exclusion_reasons_eligibility = eligibility_reasons
        
        # Raisons d'abandon
        dropout_reasons = []
        for reason_pattern in exclusion_patterns["dropout"]:
            if re.search(reason_pattern, text, re.IGNORECASE):
                dropout_reasons.append(reason_pattern.split('|')[-1])
        metrics.dropout_reasons = dropout_reasons

    def _extract_meta_analysis_data(self, text: str, metrics: AdvancedStatisticalMetrics):
        """**NOUVELLE MÉTHODE**: Extraction des données pour méta-analyse JBI."""
        # Extraction des tailles d'effet
        effect_patterns = self.patterns["effect_sizes"]
        
        # Standardized Mean Difference
        smd_match = re.search(effect_patterns["smd"], text, re.IGNORECASE)
        if not smd_match:
            smd_match = re.search(effect_patterns["cohens_d"], text, re.IGNORECASE)
        if smd_match:
            metrics.effect_size_smd = float(smd_match.group(1))
        
        # Odds Ratio
        or_match = re.search(effect_patterns["odds_ratio"], text, re.IGNORECASE)
        if or_match:
            metrics.effect_size_or = float(or_match.group(1))
        
        # Risk Ratio
        rr_match = re.search(effect_patterns["risk_ratio"], text, re.IGNORECASE)
        if rr_match:
            metrics.effect_size_rr = float(rr_match.group(1))
        
        # Intervalles de confiance (extraction plus précise)
        ci_pattern = r"(?:95%\s*CI|IC\s*95%)\s*[:=]?\s*[\[\(]?\s*(-?\d+\.\d+)\s*[,;]\s*(-?\d+\.\d+)\s*[\]\)]?"
        ci_match = re.search(ci_pattern, text, re.IGNORECASE)
        if ci_match:
            metrics.confidence_interval_lower = float(ci_match.group(1))
            metrics.confidence_interval_upper = float(ci_match.group(2))
        
        # **EXTRACTION HÉTÉROGÉNÉITÉ**
        heterogeneity_patterns = self.patterns["heterogeneity"]
        
        # I² statistic
        i2_match = re.search(heterogeneity_patterns["i2"], text, re.IGNORECASE)
        if i2_match:
            metrics.heterogeneity_i2 = float(i2_match.group(1))
        
        # Q statistic
        q_match = re.search(heterogeneity_patterns["q_statistic"], text, re.IGNORECASE)
        if q_match:
            metrics.heterogeneity_q = float(q_match.group(1))
        
        # Tau² statistic
        tau2_match = re.search(heterogeneity_patterns["tau2"], text, re.IGNORECASE)
        if tau2_match:
            metrics.heterogeneity_tau2 = float(tau2_match.group(1))
        
        # P-value pour hétérogénéité
        het_p_match = re.search(heterogeneity_patterns["heterogeneity_p"], text, re.IGNORECASE)
        if het_p_match:
            metrics.heterogeneity_p_value = float(het_p_match.group(1))
        
        # Calcul de la variance entre études si possible
        if metrics.heterogeneity_tau2 is not None:
            metrics.between_study_variance = metrics.heterogeneity_tau2

    def _extract_study_quality(self, text: str, metrics: AdvancedStatisticalMetrics):
        """**NOUVELLE MÉTHODE**: Extraction des données de qualité d'étude."""
        quality_patterns = self.patterns["quality_assessment"]
        
        # Score de qualité Jadad ou similaire
        jadad_match = re.search(quality_patterns["jadad_score"], text, re.IGNORECASE)
        if jadad_match:
            metrics.study_quality_score = float(jadad_match.group(1))
        
        # Risque de biais global
        rob_match = re.search(quality_patterns["risk_of_bias"], text, re.IGNORECASE)
        if rob_match:
            metrics.bias_risk_overall = rob_match.group(1).lower()
        
        # Domaines spécifiques de biais
        bias_patterns = self.patterns["bias_domains"]
        
        for domain, pattern in bias_patterns.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                risk_level = match.group(1).lower()
                if domain == "selection":
                    metrics.bias_risk_selection = risk_level
                elif domain == "performance":
                    metrics.bias_risk_performance = risk_level
                elif domain == "detection":
                    metrics.bias_risk_detection = risk_level
                elif domain == "attrition":
                    metrics.bias_risk_attrition = risk_level
                elif domain == "reporting":
                    metrics.bias_risk_reporting = risk_level

    def _compute_methodological_complexity(self, text: str) -> float:
        """Calcule un score de complexité méthodologique (0-5)."""
        score = 0.0
        
        if re.search(self.patterns["randomized"], text, re.IGNORECASE):
            score += 1.0
        if re.search(self.patterns["controlled"], text, re.IGNORECASE):
            score += 1.0
        if re.search(self.patterns["double_blind"], text, re.IGNORECASE):
            score += 1.0
        if re.search(self.patterns["multisite"], text, re.IGNORECASE):
            score += 1.0
        if re.search(self.patterns["longitudinal"], text, re.IGNORECASE):
            score += 1.0
            
        return score

    def _compute_alliance_quality(self, text: str) -> float:
        """Calcule un score de qualité de l'alliance thérapeutique (0-10)."""
        score = 0.0
        
        # Patterns pour alliance thérapeutique
        alliance_patterns = {
            "wai_sr": r"WAI[-\s]SR\s*[:=]?\s*(\d+(?:\.\d+)?)",
            "tasc": r"TASC\s*[:=]?\s*(\d+(?:\.\d+)?)",
            "empathy_mentions": r"\b(?:empathie|empathy|bienveillance)\b",
            "satisfaction": r"\bsatisfaction\b",
            "engagement": r"\b(?:engagement|adhésion|compliance)\b"
        }
        
        # Scores d'échelles spécifiques
        for scale in ["wai_sr", "tasc"]:
            match = re.search(alliance_patterns[scale], text, re.IGNORECASE)
            if match:
                score = max(score, float(match.group(1)))
        
        # Mentions qualitatives
        empathy_count = len(re.findall(alliance_patterns["empathy_mentions"], text, re.IGNORECASE))
        satisfaction_count = len(re.findall(alliance_patterns["satisfaction"], text, re.IGNORECASE))
        engagement_count = len(re.findall(alliance_patterns["engagement"], text, re.IGNORECASE))
        
        qualitative_score = min(5.0, (empathy_count + satisfaction_count + engagement_count) * 0.5)
        
        return max(score, qualitative_score)

    def _compute_geographic_diversity(self, text: str) -> int:
        """Compte le nombre de lieux/pays mentionnés."""
        countries_pattern = r"\b(?:pays|countries?|nations?)\b"
        locations_pattern = r"\b(?:[A-Z][a-z]+(?:,\s*[A-Z][a-z]+)*)\b"
        
        countries = len(re.findall(countries_pattern, text, re.IGNORECASE))
        locations = len(re.findall(locations_pattern, text))
        
        return max(countries, locations // 3)

    def _count_instruments(self, text: str) -> int:
        """Compte le nombre d'instruments de mesure."""
        scales_pattern = r"\b(?:échelle|scale|questionnaire|inventory)\b"
        measures_pattern = r"\b(?:mesure|measure|assessment|evaluation)\b"
        
        scales = len(re.findall(scales_pattern, text, re.IGNORECASE))
        measures = len(re.findall(measures_pattern, text, re.IGNORECASE))
        
        return scales + measures

    def _compute_rigor_score(self, text: str) -> float:
        """Score de rigueur méthodologique (0-10)."""
        rigor_keywords = [
            r"\b(?:protocole|protocol)\b",
            r"\b(?:registr[ée]|registered)\b",
            r"\b(?:IRB|comité d[''']éthique)\b",
            r"\b(?:consentement|consent)\b",
            r"\b(?:randomisation|randomization)\b"
        ]
        
        score = sum(1 for keyword in rigor_keywords
                   if re.search(keyword, text, re.IGNORECASE))
        
        return min(10.0, score * 2.0)

    def calculate_prisma_completeness(self, metrics: AdvancedStatisticalMetrics) -> float:
        """**NOUVELLE MÉTHODE**: Calcule la complétude des données PRISMA (0-1)."""
        prisma_fields = [
            metrics.participants_identified,
            metrics.participants_screened,
            metrics.participants_eligible,
            metrics.participants_included
        ]
        
        filled_fields = sum(1 for field in prisma_fields if field is not None)
        return filled_fields / len(prisma_fields)

    def calculate_meta_analysis_readiness(self, metrics: AdvancedStatisticalMetrics) -> float:
        """**NOUVELLE MÉTHODE**: Évalue la préparation pour méta-analyse (0-1)."""
        required_fields = [
            metrics.effect_size_smd or metrics.effect_size_or or metrics.effect_size_rr,
            metrics.confidence_interval_lower,
            metrics.confidence_interval_upper,
            metrics.sample_size
        ]
        
        filled_fields = sum(1 for field in required_fields if field is not None)
        return filled_fields / len(required_fields)

# **NOUVELLES FONCTIONS DE TRAITEMENT**

def enhance_with_advanced_statistics_prisma(input_csv: str, output_csv: str):
    """Version avancée avec extraction PRISMA et méta-analyse complète."""
    logger.info("🔢 Démarrage enrichissement statistique PRISMA avancé")
    
    if not Path(input_csv).exists():
        logger.error("Fichier introuvable")
        return
    
    df = pd.read_csv(input_csv)
    extractor = AdvancedStatisticalExtractor()
    
    rows = []
    
    for _, row in df.iterrows():
        # Texte combiné pour analyse complète
        text = " ".join(str(row.get(c, "")) for c in
                       ["abstract", "key_findings", "population", "intervention", 
                        "outcome_measures", "study_type", "statistical_analysis"])
        
        stats = extractor.extract(text)
        data = row.to_dict()
        
        # Métriques de base
        data.update({
            "sample_size_ext": stats.sample_size,
            "mean_age_ext": stats.mean_age,
            "std_age_ext": stats.std_age,
            "female_pct_ext": stats.female_pct,
            "p_values_ext": json.dumps(stats.p_values),
            "cohen_d_ext": json.dumps(stats.cohen_d),
            "r_ext": json.dumps(stats.correlation_r),
            "ci95_ext": json.dumps(stats.ci95),
            "follow_up_ext": stats.follow_up,
            "completion_rate_ext": stats.completion_rate
        })
        
        # Métriques contextuelles
        data.update({
            "methodological_complexity_score": stats.methodological_complexity,
            "alliance_quality_score": stats.alliance_quality_score,
            "geographic_diversity_count": stats.geographic_diversity,
            "instrument_count": stats.instrument_count,
            "rigor_score": stats.rigor_score
        })
        
        # **NOUVELLES MÉTRIQUES PRISMA**
        data.update({
            "prisma_participants_identified": stats.participants_identified,
            "prisma_participants_screened": stats.participants_screened,
            "prisma_participants_excluded_screening": stats.participants_excluded_screening,
            "prisma_exclusion_reasons_screening": json.dumps(stats.exclusion_reasons_screening or []),
            "prisma_participants_eligible": stats.participants_eligible,
            "prisma_participants_excluded_eligibility": stats.participants_excluded_eligibility,
            "prisma_exclusion_reasons_eligibility": json.dumps(stats.exclusion_reasons_eligibility or []),
            "prisma_participants_included": stats.participants_included,
            "prisma_dropout_count": stats.dropout_count,
            "prisma_dropout_reasons": json.dumps(stats.dropout_reasons or [])
        })
        
        # **NOUVELLES MÉTRIQUES MÉTA-ANALYSE**
        data.update({
            "meta_effect_size_smd": stats.effect_size_smd,
            "meta_effect_size_or": stats.effect_size_or,
            "meta_effect_size_rr": stats.effect_size_rr,
            "meta_ci_lower": stats.confidence_interval_lower,
            "meta_ci_upper": stats.confidence_interval_upper,
            "meta_heterogeneity_i2": stats.heterogeneity_i2,
            "meta_heterogeneity_q": stats.heterogeneity_q,
            "meta_heterogeneity_tau2": stats.heterogeneity_tau2,
            "meta_heterogeneity_p": stats.heterogeneity_p_value,
            "meta_between_study_variance": stats.between_study_variance
        })
        
        # **NOUVELLES MÉTRIQUES QUALITÉ**
        data.update({
            "quality_study_score": stats.study_quality_score,
            "quality_bias_risk_overall": stats.bias_risk_overall,
            "quality_bias_risk_selection": stats.bias_risk_selection,
            "quality_bias_risk_performance": stats.bias_risk_performance,
            "quality_bias_risk_detection": stats.bias_risk_detection,
            "quality_bias_risk_attrition": stats.bias_risk_attrition,
            "quality_bias_risk_reporting": stats.bias_risk_reporting
        })
        
        # **SCORES DE COMPLÉTUDE**
        data["prisma_completeness_score"] = extractor.calculate_prisma_completeness(stats)
        data["meta_analysis_readiness_score"] = extractor.calculate_meta_analysis_readiness(stats)
        
        # Score de richesse statistique amélioré
        statistical_richness = (
            (1.0 if stats.sample_size else 0.0) +
            (1.0 if stats.mean_age else 0.0) +
            (1.0 if stats.p_values else 0.0) +
            (1.0 if stats.cohen_d or stats.effect_size_smd else 0.0) +
            (stats.methodological_complexity / 5.0 if stats.methodological_complexity else 0.0) +
            (min(stats.alliance_quality_score or 0, 5.0) / 5.0) +
            (min(stats.instrument_count or 0, 5.0) / 5.0) +
            ((stats.rigor_score or 0) / 10.0) +
            (extractor.calculate_prisma_completeness(stats)) +
            (extractor.calculate_meta_analysis_readiness(stats))
        ) / 10.0
        
        data["statistical_richness_score"] = statistical_richness
        
        rows.append(data)
    
    pd.DataFrame(rows).to_csv(output_csv, index=False)
    logger.info("✅ Enrichissement statistique PRISMA avancé terminé")

# Fonction de compatibilité (existante)
def enhance_with_advanced_statistics(input_csv: str, output_csv: str):
    """Fonction existante maintenue pour compatibilité."""
    enhance_with_advanced_statistics_prisma(input_csv, output_csv)

def enhance_with_statistics(input_csv: str, output_csv: str):
    """Version de base pour compatibilité."""
    logger.info("🔢 Démarrage enrichissement statistique")
    
    if not Path(input_csv).exists():
        logger.error("Fichier introuvable")
        return
    
    df = pd.read_csv(input_csv)
    extractor = AdvancedStatisticalExtractor()
    
    rows = []
    
    for _, row in df.iterrows():
        text = " ".join(str(row.get(c, "")) for c in
                       ["abstract", "key_findings", "population"])
        
        stats = extractor.extract(text)
        data = row.to_dict()
        
        # Métriques de base seulement
        data.update({
            "sample_size_ext": stats.sample_size,
            "mean_age_ext": stats.mean_age,
            "std_age_ext": stats.std_age,
            "female_pct_ext": stats.female_pct,
            "p_values_ext": json.dumps(stats.p_values),
            "cohen_d_ext": json.dumps(stats.cohen_d),
            "r_ext": json.dumps(stats.correlation_r),
            "ci95_ext": json.dumps(stats.ci95),
            "follow_up_ext": stats.follow_up,
            "completion_rate_ext": stats.completion_rate
        })
        
        rows.append(data)
    
    pd.DataFrame(rows).to_csv(output_csv, index=False)
    logger.info("✅ Enrichissement statistique terminé")

def generate_prisma_flow_data(input_csv: str, output_file: str = "prisma_flow_data.json"):
    """**NOUVELLE FONCTION**: Génère les données PRISMA pour diagramme de flux."""
    logger.info("📊 Génération des données PRISMA pour diagramme de flux")
    
    if not Path(input_csv).exists():
        logger.error("Fichier introuvable")
        return
    
    df = pd.read_csv(input_csv)
    
    # Agrégation des données PRISMA
    prisma_data = {
        "identification": {
            "total_identified": df['prisma_participants_identified'].sum() if 'prisma_participants_identified' in df.columns else 0,
            "unique_records": len(df)
        },
        "screening": {
            "total_screened": df['prisma_participants_screened'].sum() if 'prisma_participants_screened' in df.columns else 0,
            "excluded_screening": df['prisma_participants_excluded_screening'].sum() if 'prisma_participants_excluded_screening' in df.columns else 0
        },
        "eligibility": {
            "full_text_assessed": df['prisma_participants_eligible'].sum() if 'prisma_participants_eligible' in df.columns else 0,
            "excluded_eligibility": df['prisma_participants_excluded_eligibility'].sum() if 'prisma_participants_excluded_eligibility' in df.columns else 0
        },
        "inclusion": {
            "studies_included": df['prisma_participants_included'].sum() if 'prisma_participants_included' in df.columns else 0,
            "participants_included": df['sample_size_ext'].sum() if 'sample_size_ext' in df.columns else 0
        },
        "quality_metrics": {
            "avg_completeness": df['prisma_completeness_score'].mean() if 'prisma_completeness_score' in df.columns else 0,
            "meta_analysis_ready": df['meta_analysis_readiness_score'].mean() if 'meta_analysis_readiness_score' in df.columns else 0
        }
    }
    
    # Sauvegarde
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(prisma_data, f, indent=2, ensure_ascii=False)
    
    logger.info(f"✅ Données PRISMA sauvées: {output_file}")
    return prisma_data

if __name__ == "__main__":
    # Test de la nouvelle fonctionnalité
    test_data = """
    This randomized controlled trial included N=194 participants with schizophrenia. 
    Mean age was 42.3 ± 8.5 years, 58% male. We screened 350 participants and excluded 
    156 due to eligibility criteria. Cohen's d=0.33, 95% CI [0.99, 7.79], p=0.01. 
    I²=45%, Q=12.5, τ²=0.08. Risk of bias was low for selection and detection, 
    but high for performance bias.
    """
    
    extractor = AdvancedStatisticalExtractor()
    result = extractor.extract(test_data)
    
    print("Test d'extraction avancée:")
    print(f"- Participants inclus: {result.participants_included}")
    print(f"- Effet (Cohen's d): {result.effect_size_smd}")
    print(f"- Hétérogénéité I²: {result.heterogeneity_i2}")
    print(f"- Complétude PRISMA: {extractor.calculate_prisma_completeness(result):.2f}")
    print(f"- Préparation méta-analyse: {extractor.calculate_meta_analysis_readiness(result):.2f}")
