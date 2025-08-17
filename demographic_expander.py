#!/usr/bin/env python3

"""
👥 Expansion démographique avancée avec mapping PRISMA et JBI

Segmentation fine, métriques de représentativité et mapping vers items PRISMA/JBI
Mapping « Participants » → Items PRISMA (âge moyen, sexe, critères d'inclusion) et JBI (populations spécifiques, équité)
"""

import re, logging, pandas as pd, json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional, List, Dict, Any

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class AdvancedDemographics:
    # Métriques de base existantes
    sample_size: Optional[int] = None
    age_mean: Optional[float] = None
    age_std: Optional[float] = None
    age_range: Optional[str] = None
    female_pct: Optional[float] = None
    male_pct: Optional[float] = None
    education: Optional[str] = None
    employment: Optional[str] = None
    marital: Optional[str] = None
    ethnicity: Optional[str] = None
    location: Optional[str] = None

    # Métriques avancées existantes
    age_categories: Optional[Dict[str, float]] = None
    ethnic_diversity_score: Optional[float] = None
    education_levels: Optional[List[str]] = None
    dropout_rate: Optional[float] = None
    representativeness_score: Optional[float] = None
    population_type: Optional[str] = None

    # **NOUVEAUX CHAMPS PRISMA 2020**
    prisma_participant_characteristics: Optional[str] = None
    prisma_eligibility_criteria: Optional[str] = None
    prisma_inclusion_criteria: Optional[str] = None
    prisma_exclusion_criteria: Optional[str] = None
    prisma_baseline_demographics: Optional[str] = None
    prisma_sample_size_calculation: Optional[str] = None
    prisma_recruitment_methods: Optional[str] = None
    prisma_setting_description: Optional[str] = None

    # **NOUVEAUX CHAMPS JBI (ÉQUITÉ ET POPULATIONS SPÉCIFIQUES)**
    jbi_population_specifics: Optional[str] = None
    jbi_equity_considerations: Optional[str] = None
    jbi_vulnerable_populations: Optional[str] = None
    jbi_health_disparities: Optional[str] = None
    jbi_social_determinants: Optional[str] = None
    jbi_cultural_considerations: Optional[str] = None
    jbi_accessibility_barriers: Optional[str] = None
    jbi_representation_adequacy: Optional[float] = None

class AdvancedDemographicExtractor:
    def __init__(self):
        self.patterns = {
            # Patterns de base améliorés
            "age": r"âge\s+moyen\s*[:=]\s*(\d+(?:\.\d+)?)\s*±\s*(\d+(?:\.\d+)?)",
            "age_range": r"(\d{1,2})[-–](\d{1,2})\s*ans",
            "female_pct": [r"(\d+(?:\.\d+)?)%\s*femmes", r"sexe.*?(\d+(?:\.\d+)?)%.*?f[ée]minin"],
            "education": r"niveau\s+d['']éducation\s*[:=]\s*([\w\s,]+)",
            "employment": r"statut\s+d['']emploi\s*[:=]\s*([\w\s,]+)",
            "marital": r"état\s+civil\s*[:=]\s*([\w\s,]+)",
            "ethnicity": r"ethnie\s*[:=]\s*([\w\s,]+)",
            "location": r"lieu\s*[:=]\s*([\w\s,]+)",
            "sample_size": r"\b[Nn]\s*=\s*(\d+)\b",

            # **NOUVEAUX PATTERNS PRISMA**
            "prisma_eligibility": {
                "inclusion_criteria": r"critères?\s+d['']inclusion\s*[:=]\s*([^.;]+)",
                "exclusion_criteria": r"critères?\s+d['']exclusion\s*[:=]\s*([^.;]+)",
                "eligibility_criteria": r"critères?\s+d['']éligibilité\s*[:=]\s*([^.;]+)"
            },
            "prisma_baseline": {
                "demographics": r"données?\s+(?:de\s+)?base\s*[:=]\s*([^.;]+)",
                "characteristics": r"caractéristiques?\s+(?:de\s+)?base\s*[:=]\s*([^.;]+)",
                "participant_flow": r"flux\s+des?\s+participants?\s*[:=]\s*([^.;]+)"
            },
            "prisma_recruitment": {
                "recruitment_method": r"méthode\s+de\s+recrutement\s*[:=]\s*([^.;]+)",
                "recruitment_setting": r"lieu\s+de\s+recrutement\s*[:=]\s*([^.;]+)",
                "sampling_method": r"méthode\s+d['']échantillonnage\s*[:=]\s*([^.;]+)"
            },

            # **NOUVEAUX PATTERNS JBI (ÉQUITÉ)**
            "jbi_equity": {
                "vulnerable_populations": [
                    r"\b(?:populations?\s+vulnérables?|vulnerable\s+populations?)\b",
                    r"\b(?:minorités?|minorities?)\b",
                    r"\b(?:populations?\s+défavorisées?|disadvantaged\s+populations?)\b"
                ],
                "health_disparities": [
                    r"\b(?:disparités?\s+de\s+santé|health\s+disparities?)\b",
                    r"\b(?:inégalités?\s+de\s+santé|health\s+inequalities?)\b",
                    r"\b(?:équité\s+en\s+santé|health\s+equity)\b"
                ],
                "social_determinants": [
                    r"\b(?:déterminants?\s+sociaux?|social\s+determinants?)\b",
                    r"\b(?:facteurs?\s+socio-économiques?|socioeconomic\s+factors?)\b",
                    r"\b(?:statut\s+socio-économique|socioeconomic\s+status)\b"
                ],
                "cultural_considerations": [
                    r"\b(?:considérations?\s+culturelles?|cultural\s+considerations?)\b",
                    r"\b(?:sensibilité\s+culturelle|cultural\s+sensitivity)\b",
                    r"\b(?:diversité\s+culturelle|cultural\s+diversity)\b"
                ],
                "accessibility_barriers": [
                    r"\b(?:barrières?\s+d['']accès|access\s+barriers?)\b",
                    r"\b(?:obstacles?\s+à\s+l['']accès|barriers?\s+to\s+access)\b",
                    r"\b(?:accessibilité|accessibility)\b"
                ]
            },

            # Patterns existants pour métriques avancées
            "age_categories": {
                "adolescents": r"\b(?:adolescents?|teenagers?)\b.*?(\d+(?:\.\d+)?)%",
                "adultes_jeunes": r"\b(?:jeunes?\s*adultes?|young\s*adults?)\b.*?(\d+(?:\.\d+)?)%",
                "seniors": r"\b(?:seniors?|personnes?\s*âg[ée]es?)\b.*?(\d+(?:\.\d+)?)%"
            },
            "ethnic_groups": [
                r"caucasien.*?(\d+(?:\.\d+)?)%",
                r"africain.*?(\d+(?:\.\d+)?)%",
                r"asiatique.*?(\d+(?:\.\d+)?)%",
                r"hispanique.*?(\d+(?:\.\d+)?)%"
            ],
            "education_levels": [
                r"\b(?:primaire|elementary)\b",
                r"\b(?:secondaire|secondary|high\s*school)\b",
                r"\b(?:universitaire|university|college)\b",
                r"\b(?:post-?graduée?|graduate)\b"
            ],
            "dropout": r"(?:abandon|dropout|attrition).*?(\d+(?:\.\d+)?)%",
            "population_types": [
                r"\b(?:clinique|clinical)\b",
                r"\b(?:communautaire|community)\b",
                r"\b(?:numérique|digital|online)\b",
                r"\b(?:hospitalier|hospital)\b"
            ]
        }

    def extract(self, text: str) -> AdvancedDemographics:
        d = AdvancedDemographics()

        # Extraction de base (existante)
        m = re.search(self.patterns["sample_size"], text)
        d.sample_size = int(m.group(1)) if m else None

        m = re.search(self.patterns["age"], text)
        if m:
            d.age_mean, d.age_std = float(m.group(1)), float(m.group(2))

        m = re.search(self.patterns["age_range"], text)
        if m:
            d.age_range = f"{m.group(1)}-{m.group(2)} ans"

        # Extraction du pourcentage féminin avec patterns multiples
        for pat in self.patterns["female_pct"]:
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                d.female_pct = float(m.group(1))
                d.male_pct = 100 - d.female_pct
                break

        # Extraction de base des caractéristiques
        for field in ["education", "employment", "marital", "ethnicity", "location"]:
            m = re.search(self.patterns[field], text, re.IGNORECASE)
            if m:
                setattr(d, field, m.group(1).strip().title())

        # Extractions avancées existantes
        d.age_categories = self._extract_age_categories(text)
        d.ethnic_diversity_score = self._compute_ethnic_diversity(text)
        d.education_levels = self._extract_education_levels(text)
        d.dropout_rate = self._extract_dropout_rate(text)
        d.representativeness_score = self._compute_representativeness(text)
        d.population_type = self._identify_population_type(text)

        # **NOUVELLES EXTRACTIONS PRISMA**
        self._extract_prisma_demographics(text, d)

        # **NOUVELLES EXTRACTIONS JBI**
        self._extract_jbi_equity_demographics(text, d)

        return d

    def _extract_prisma_demographics(self, text: str, demographics: AdvancedDemographics):
        """**NOUVELLE MÉTHODE**: Extraction des éléments PRISMA spécifiques aux participants."""
        
        # Critères d'éligibilité PRISMA
        prisma_eligibility = self.patterns["prisma_eligibility"]
        
        for criteria_type, pattern in prisma_eligibility.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                if criteria_type == "inclusion_criteria":
                    demographics.prisma_inclusion_criteria = match.group(1).strip()
                elif criteria_type == "exclusion_criteria":
                    demographics.prisma_exclusion_criteria = match.group(1).strip()
                elif criteria_type == "eligibility_criteria":
                    demographics.prisma_eligibility_criteria = match.group(1).strip()

        # Données de base PRISMA
        prisma_baseline = self.patterns["prisma_baseline"]
        
        baseline_elements = []
        for baseline_type, pattern in prisma_baseline.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                baseline_elements.append(f"{baseline_type}: {match.group(1).strip()}")
        
        if baseline_elements:
            demographics.prisma_baseline_demographics = "; ".join(baseline_elements)

        # Méthodes de recrutement PRISMA
        prisma_recruitment = self.patterns["prisma_recruitment"]
        
        recruitment_elements = []
        for recruitment_type, pattern in prisma_recruitment.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                recruitment_elements.append(f"{recruitment_type}: {match.group(1).strip()}")
        
        if recruitment_elements:
            demographics.prisma_recruitment_methods = "; ".join(recruitment_elements)

        # Caractéristiques générales des participants PRISMA
        participant_info = []
        if demographics.sample_size:
            participant_info.append(f"N={demographics.sample_size}")
        if demographics.age_mean:
            age_info = f"âge moyen {demographics.age_mean}"
            if demographics.age_std:
                age_info += f" ± {demographics.age_std}"
            participant_info.append(age_info)
        if demographics.female_pct:
            participant_info.append(f"{demographics.female_pct}% femmes")
        
        demographics.prisma_participant_characteristics = "; ".join(participant_info)

        # Calcul d'échantillon (inféré)
        sample_calc_patterns = [
            r"calcul\s+d['']échantillon\s*[:=]\s*([^.;]+)",
            r"taille\s+d['']échantillon\s+calculée\s*[:=]\s*([^.;]+)",
            r"power\s+analysis\s*[:=]\s*([^.;]+)"
        ]
        
        for pattern in sample_calc_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                demographics.prisma_sample_size_calculation = match.group(1).strip()
                break

        # Description du cadre
        setting_patterns = [
            r"cadre\s+d['']étude\s*[:=]\s*([^.;]+)",
            r"contexte\s*[:=]\s*([^.;]+)",
            r"setting\s*[:=]\s*([^.;]+)"
        ]
        
        for pattern in setting_patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                demographics.prisma_setting_description = match.group(1).strip()
                break

    def _extract_jbi_equity_demographics(self, text: str, demographics: AdvancedDemographics):
        """**NOUVELLE MÉTHODE**: Extraction des considérations d'équité JBI."""
        
        jbi_equity = self.patterns["jbi_equity"]
        
        # Populations vulnérables
        vulnerable_mentions = []
        for pattern in jbi_equity["vulnerable_populations"]:
            if re.search(pattern, text, re.IGNORECASE):
                vulnerable_mentions.append(pattern.split('|')[-1] if '|' in pattern else pattern)
        
        if vulnerable_mentions:
            demographics.jbi_vulnerable_populations = "; ".join(vulnerable_mentions)

        # Disparités de santé
        disparity_mentions = []
        for pattern in jbi_equity["health_disparities"]:
            if re.search(pattern, text, re.IGNORECASE):
                disparity_mentions.append(pattern.split('|')[-1] if '|' in pattern else pattern)
        
        if disparity_mentions:
            demographics.jbi_health_disparities = "; ".join(disparity_mentions)

        # Déterminants sociaux
        social_mentions = []
        for pattern in jbi_equity["social_determinants"]:
            if re.search(pattern, text, re.IGNORECASE):
                social_mentions.append(pattern.split('|')[-1] if '|' in pattern else pattern)
        
        if social_mentions:
            demographics.jbi_social_determinants = "; ".join(social_mentions)

        # Considérations culturelles
        cultural_mentions = []
        for pattern in jbi_equity["cultural_considerations"]:
            if re.search(pattern, text, re.IGNORECASE):
                cultural_mentions.append(pattern.split('|')[-1] if '|' in pattern else pattern)
        
        if cultural_mentions:
            demographics.jbi_cultural_considerations = "; ".join(cultural_mentions)

        # Barrières d'accessibilité
        accessibility_mentions = []
        for pattern in jbi_equity["accessibility_barriers"]:
            if re.search(pattern, text, re.IGNORECASE):
                accessibility_mentions.append(pattern.split('|')[-1] if '|' in pattern else pattern)
        
        if accessibility_mentions:
            demographics.jbi_accessibility_barriers = "; ".join(accessibility_mentions)

        # Score d'adéquation de la représentation JBI
        representation_score = 0.0
        
        # Critères de représentation
        if demographics.ethnic_diversity_score and demographics.ethnic_diversity_score > 5:
            representation_score += 0.3
        
        if vulnerable_mentions:
            representation_score += 0.2
        
        if cultural_mentions:
            representation_score += 0.2
        
        if demographics.representativeness_score and demographics.representativeness_score > 7:
            representation_score += 0.3
        
        demographics.jbi_representation_adequacy = min(1.0, representation_score)

        # Spécificités de population JBI (synthèse)
        population_specifics = []
        
        if demographics.jbi_vulnerable_populations:
            population_specifics.append(f"Populations vulnérables: {demographics.jbi_vulnerable_populations}")
        
        if demographics.jbi_health_disparities:
            population_specifics.append(f"Disparités: {demographics.jbi_health_disparities}")
        
        if demographics.jbi_social_determinants:
            population_specifics.append(f"Déterminants sociaux: {demographics.jbi_social_determinants}")
        
        if population_specifics:
            demographics.jbi_population_specifics = "; ".join(population_specifics)

        # Considérations d'équité JBI (synthèse)
        equity_considerations = []
        
        if demographics.jbi_cultural_considerations:
            equity_considerations.append(f"Culture: {demographics.jbi_cultural_considerations}")
        
        if demographics.jbi_accessibility_barriers:
            equity_considerations.append(f"Accessibilité: {demographics.jbi_accessibility_barriers}")
        
        if demographics.jbi_representation_adequacy > 0.5:
            equity_considerations.append(f"Représentation adéquate (score: {demographics.jbi_representation_adequacy:.2f})")
        
        if equity_considerations:
            demographics.jbi_equity_considerations = "; ".join(equity_considerations)

    # Méthodes existantes (inchangées)
    def _extract_age_categories(self, text: str) -> Optional[Dict[str, float]]:
        """Extrait les catégories d'âge avec pourcentages"""
        categories = {}
        for cat, pattern in self.patterns["age_categories"].items():
            m = re.search(pattern, text, re.IGNORECASE)
            if m:
                categories[cat] = float(m.group(1))
        return categories if categories else None

    def _compute_ethnic_diversity(self, text: str) -> Optional[float]:
        """Calcule un score de diversité ethnique (0-10)"""
        ethnic_counts = []
        for pattern in self.patterns["ethnic_groups"]:
            matches = re.findall(pattern, text, re.IGNORECASE)
            ethnic_counts.extend([float(m) for m in matches])

        if not ethnic_counts:
            return None

        # Score basé sur nombre de groupes et équilibré
        num_groups = len(ethnic_counts)
        balance_score = 1.0 - (max(ethnic_counts) - min(ethnic_counts)) / 100.0
        return min(10.0, num_groups * 2.0 * balance_score)

    def _extract_education_levels(self, text: str) -> Optional[List[str]]:
        """Extrait les niveaux d'éducation mentionnés"""
        levels = []
        level_names = ["primaire", "secondaire", "universitaire", "post-graduée"]
        for i, pattern in enumerate(self.patterns["education_levels"]):
            if re.search(pattern, text, re.IGNORECASE):
                levels.append(level_names[i])
        return levels if levels else None

    def _extract_dropout_rate(self, text: str) -> Optional[float]:
        """Extrait le taux d'abandon/attrition"""
        m = re.search(self.patterns["dropout"], text, re.IGNORECASE)
        return float(m.group(1)) if m else None

    def _compute_representativeness(self, text: str) -> Optional[float]:
        """Score de représentativité basé sur diversité et taille échantillon"""
        score = 0.0
        
        # Bonus pour taille échantillon
        if "large" in text.lower() or "grand" in text.lower():
            score += 2.0
        
        # Bonus pour diversité géographique
        if re.search(r"\bmulti[- ]?site\b", text, re.IGNORECASE):
            score += 2.0
        
        # Bonus pour diversité démographique
        if re.search(r"\bdivers[ée]?\b", text, re.IGNORECASE):
            score += 2.0
        
        # Bonus pour recrutement communautaire
        if re.search(r"\bcommunautaire\b", text, re.IGNORECASE):
            score += 2.0
        
        return min(10.0, score) if score > 0 else None

    def _identify_population_type(self, text: str) -> Optional[str]:
        """Identifie le type de population"""
        for pattern in self.patterns["population_types"]:
            if re.search(pattern, text, re.IGNORECASE):
                match = re.search(pattern, text, re.IGNORECASE)
                return match.group(0).lower()
        return None

# Fonction de base pour compatibilité
def expand_demographics(input_csv: str, output_csv: str):
    logger.info("👥 Démarrage expansion démographique")
    
    if not Path(input_csv).exists():
        logger.error("Fichier introuvable")
        return

    df = pd.read_csv(input_csv)
    extractor = AdvancedDemographicExtractor()
    rows = []

    for _, row in df.iterrows():
        text = " ".join(str(row.get(c, "")) for c in ["abstract", "population"])
        demo = extractor.extract(text)
        data = row.to_dict()

        # Ajout des métriques de base
        for k, v in asdict(demo).items():
            if k not in ["age_categories", "education_levels"]:
                data[f"demo_{k}"] = v

        rows.append(data)

    pd.DataFrame(rows).to_csv(output_csv, index=False)
    logger.info("✅ Expansion démographique terminée")

# **FONCTION AVANCÉE MISE À JOUR**
def expand_advanced_demographics(input_csv: str, output_csv: str):
    logger.info("👥 Démarrage expansion démographique avancée avec PRISMA et JBI")
    
    if not Path(input_csv).exists():
        logger.error("Fichier introuvable")
        return

    df = pd.read_csv(input_csv)
    extractor = AdvancedDemographicExtractor()
    rows = []

    for _, row in df.iterrows():
        # Texte combiné enrichi
        text = " ".join(str(row.get(c, "")) for c in 
                       ["abstract", "population", "intervention", "eligibility_criteria", 
                        "study_characteristics", "conclusions"])
        
        demo = extractor.extract(text)
        data = row.to_dict()

        # Métriques de base et avancées
        for k, v in asdict(demo).items():
            if k == "age_categories" and v:
                data[f"demo_{k}"] = json.dumps(v)
            elif k == "education_levels" and v:
                data[f"demo_{k}"] = json.dumps(v)
            else:
                data[f"demo_{k}"] = v

        # **SCORES DE RICHESSE DÉMOGRAPHIQUE AMÉLIORÉS**
        richness_components = [
            1.0 if demo.sample_size else 0.0,
            1.0 if demo.age_mean else 0.0,
            1.0 if demo.female_pct else 0.0,
            1.0 if demo.education else 0.0,
            1.0 if demo.location else 0.0,
            1.0 if demo.age_categories else 0.0,
            (demo.ethnic_diversity_score or 0) / 10.0,
            1.0 if demo.education_levels else 0.0,
            (demo.representativeness_score or 0) / 10.0,
            1.0 if demo.population_type else 0.0,
            # **NOUVEAUX COMPOSANTS PRISMA**
            1.0 if demo.prisma_participant_characteristics else 0.0,
            1.0 if demo.prisma_eligibility_criteria else 0.0,
            1.0 if demo.prisma_inclusion_criteria else 0.0,
            1.0 if demo.prisma_baseline_demographics else 0.0,
            # **NOUVEAUX COMPOSANTS JBI**
            1.0 if demo.jbi_population_specifics else 0.0,
            1.0 if demo.jbi_equity_considerations else 0.0,
            (demo.jbi_representation_adequacy or 0),
            1.0 if demo.jbi_vulnerable_populations else 0.0
        ]

        data["demographic_richness_score"] = sum(richness_components) / len(richness_components)

        # **SCORES SPÉCIALISÉS PRISMA ET JBI**
        
        # Score de complétude PRISMA démographique
        prisma_demo_components = [
            demo.prisma_participant_characteristics,
            demo.prisma_eligibility_criteria,
            demo.prisma_inclusion_criteria,
            demo.prisma_exclusion_criteria,
            demo.prisma_baseline_demographics
        ]
        prisma_demo_score = sum(1 for c in prisma_demo_components if c) / len(prisma_demo_components)
        data["prisma_demographic_completeness_score"] = prisma_demo_score

        # Score d'équité JBI
        jbi_equity_components = [
            demo.jbi_equity_considerations,
            demo.jbi_vulnerable_populations,
            demo.jbi_health_disparities,
            demo.jbi_social_determinants,
            demo.jbi_cultural_considerations,
            demo.jbi_accessibility_barriers
        ]
        jbi_equity_score = sum(1 for c in jbi_equity_components if c) / len(jbi_equity_components)
        data["jbi_equity_score"] = jbi_equity_score

        # Score de représentativité combiné
        representation_factors = [
            (demo.ethnic_diversity_score or 0) / 10.0,
            (demo.representativeness_score or 0) / 10.0,
            (demo.jbi_representation_adequacy or 0),
            1.0 if demo.jbi_vulnerable_populations else 0.0
        ]
        data["combined_representation_score"] = sum(representation_factors) / len(representation_factors)

        rows.append(data)

    pd.DataFrame(rows).to_csv(output_csv, index=False)
    logger.info("✅ Expansion démographique avancée avec PRISMA et JBI terminée")

    # Statistiques finales
    total_records = len(rows)
    high_prisma_completeness = sum(1 for r in rows if r.get("prisma_demographic_completeness_score", 0) >= 0.7)
    high_jbi_equity = sum(1 for r in rows if r.get("jbi_equity_score", 0) >= 0.5)
    
    logger.info(f"📊 Statistiques démographiques:")
    logger.info(f" • Total d'enregistrements: {total_records}")
    logger.info(f" • Complétude PRISMA élevée (≥0.7): {high_prisma_completeness} ({high_prisma_completeness/total_records*100:.1f}%)")
    logger.info(f" • Score d'équité JBI élevé (≥0.5): {high_jbi_equity} ({high_jbi_equity/total_records*100:.1f}%)")
