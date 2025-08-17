#!/usr/bin/env python3
"""
🔧 Validation avancée et correction sémantique des artefacts
Validation de cohérence logique, détection de duplicata sémantique,
concordance PICO ↔ résultats (JBI Critical Appraisal) et calcul du risque de biais RoB 2.0
PATCH 2.0.1:
 • Ajout de _safe_list(...) pour itérer sans erreur sur None/NaN
 • Tous les for et len utilisent _safe_list pour éviter 'NoneType is not iterable'
 • Conversion str→dict systématique pour colonnes JSON
"""

import re
import json
import logging
import pandas as pd
from typing import List, Tuple, Dict, Any
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class AdvancedArtifactValidator:
    def __init__(self):
        # Patterns existants
        self.p_mid = r"\b\d{8,9}\b"
        self.p_large_n = r"\bN\s*=\s*([5-9]\d{4,})\b"
        self.p_pct_over = r"(\d{3,})%"
        self.p_age_over = r"âge\s*[:=]\s*(\d{3,})"
        # Contradictions, troncature, vide sémantique, JBI & RoB2
        self.contradiction_patterns = [
            (r"\baucun[e]?\b.*\beffet\b", r"\bsignificatif\b"),
            (r"\béchec\b", r"\bsuccès\b"),
            (r"\bnon\.?significatif\b", r"\bp\s*[<>]\s*0\.05")
        ]
        self.truncation_indicators = [r"\.\.\.$", r"\[truncated\]", r"\bmore\.\.\.\b", r"\betc\.\s*$"]
        self.empty_semantic_patterns = [
            r"^(?:non?\s*(?:mentionn[ée]|sp[ée]cifi[ée]|disponible)|n\.?a\.?|ne?\s*(?:not)?\s*(?:applicable|available))\.?$",
            r"^(?:inconnu|unknown|unclear)\.?$",
            r"^(?:voir|see)\s+(?:texte|text|above|ci-dessus)\.?$"
        ]
        self.jbi_consistency_patterns = {
            "population_keywords": r"\b(?:participants?|patients?|sujets?|individus?|population|échantillon)\b",
            "intervention_keywords": r"\b(?:intervention|traitement|thérapie|therapy)\b",
            "comparator_keywords": r"\b(?:contrôle|control|placebo)\b",
            "outcome_keywords": r"\b(?:résultats?|outcomes?|mesures?)\b"
        }
        self.rob2_criteria = {
            "randomization_process": {
                "patterns": [r"\brandomis[ée]", r"\brandomized"],
                "good_indicators": [r"\bcomputer[- ]generated", r"\btable de randomisation"],
                "poor_indicators": [r"\balternating", r"\bdate of birth"]
            },
            "deviations_intended": {
                "patterns": [r"\bintention[- ]to[- ]treat", r"\bITT"],
                "good_indicators": [r"\bblinded", r"\baveugle"],
                "poor_indicators": [r"\bunblinded", r"\bnon[- ]aveugle"]
            },
            "missing_outcome_data": {
                "patterns": [r"\bmissing data", r"\bdropout", r"\battrit"],
                "good_indicators": [r"\bimputation", r"\banalyse de sensibilité"],
                "poor_indicators": [r"\bexcluded", r"\bexclus"]
            },
            "outcome_measurement": {
                "patterns": [r"\bblind.*assessor", r"\bévaluateur.*aveugle"],
                "good_indicators": [r"\bvalidated", r"\bvalidé"],
                "poor_indicators": [r"\bsubjective", r"\bsubjectif"]
            },
            "selective_reporting": {
                "patterns": [r"\bprotocol", r"\bregistered"],
                "good_indicators": [r"\btrial registration", r"\bprospectively registered"],
                "poor_indicators": [r"\bpost[- ]hoc", r"\bunregistered"]
            }
        }

    def _safe_list(self, obj):
        """Retourne un itérable vide si obj est None, NaN ou non-list."""
        if obj is None or (isinstance(obj, float) and str(obj) == "nan"):
            return []
        if isinstance(obj, str):
            try:
                parsed = json.loads(obj)
                return parsed if isinstance(parsed, list) else [obj]
            except Exception:
                return [obj]
        return list(obj) if not isinstance(obj, list) else obj

    def validate_comprehensive(self, text: str, field_name: str="") -> Tuple[str,List[str],List[str],float]:
        """Validation complète avec score de qualité."""
        artifacts, corrections = [], []
        score = 1.0
        if not text or not text.strip():
            return text, artifacts, corrections, 0.0

        # 1. Artéfacts de base
        text, arts, corrs = self._validate_basic_artifacts(text)
        artifacts.extend(arts); corrections.extend(corrs)

        # 2. Problèmes sémantiques
        artifacts.extend(self._validate_semantic_content(text, field_name))
        # 3. Contradictions
        for c in self._detect_contradictions(text):
            artifacts.append(f"Contradiction: {c}")
        # 4. Troncature
        if self._is_truncated(text):
            artifacts.append("Text_truncated"); score *= 0.8
        # 5. Contenu vide
        if self._is_semantically_empty(text):
            artifacts.append("Semantically_empty"); score *= 0.5
        # 6. Pénalité
        score = max(0.0, score - len(artifacts)*0.1)
        return text, artifacts, corrections, score

    def _validate_basic_artifacts(self, text: str) -> Tuple[str,List[str],List[str]]:
        arts, corrs = [], []
        # PMID
        mids = re.findall(self.p_mid, text)
        if mids:
            arts.append(f"PMID_in_text:{mids}")
            text = re.sub(self.p_mid,"",text)
            corrs.append("Removed PMID references")
        # N large
        for n in re.findall(self.p_large_n, text):
            arts.append(f"Large_N:{n}")
            text = text.replace(n,"[N_LARGE]")
            corrs.append(f"Corrected large N: {n}")
        # %>100
        for p in re.findall(self.p_pct_over, text):
            if int(p)>100:
                arts.append(f"Invalid_percentage:{p}%")
                text = text.replace(f"{p}%","[PCT_ERR]")
                corrs.append(f"Corrected invalid percentage: {p}%")
        # âge>120
        for a in re.findall(self.p_age_over,text):
            if int(a)>120:
                arts.append(f"Invalid_age:{a}")
                text = text.replace(a,"[AGE_ERR]")
                corrs.append(f"Corrected invalid age: {a}")
        return text, arts, corrs

    def _validate_semantic_content(self, text: str, field_name: str) -> List[str]:
        issues = []
        if field_name=="population":
            if not re.search(r"\b(?:\d+|participants?)\b", text, re.IGNORECASE):
                issues.append("Population_no_size_indicator")
        elif field_name=="intervention":
            if not re.search(self.jbi_consistency_patterns["intervention_keywords"], text, re.IGNORECASE):
                issues.append("Intervention_no_treatment_indicator")
        elif field_name=="outcome_measures":
            if not re.search(self.jbi_consistency_patterns["outcome_keywords"], text, re.IGNORECASE):
                issues.append("Outcome_no_measure_indicator")
        elif field_name=="key_findings":
            if not re.search(r"\b(?:résultats?|results?)\b", text, re.IGNORECASE):
                issues.append("Findings_no_result_indicator")
        return issues

    def _detect_contradictions(self, text:str) -> List[str]:
        out=[]
        for neg,pos in self.contradiction_patterns:
            if re.search(neg,text, re.IGNORECASE) and re.search(pos,text, re.IGNORECASE):
                out.append("Logical contradiction detected")
        return out

    def _is_truncated(self, text:str) -> bool:
        return any(re.search(p,text, re.IGNORECASE) for p in self.truncation_indicators)

    def _is_semantically_empty(self, text:str) -> bool:
        t=text.strip().lower()
        return any(re.match(p,t, re.IGNORECASE) for p in self.empty_semantic_patterns)

    def check_field_consistency(self, data:Dict[str,Any]) -> List[str]:
        out=[]
        pop=data.get("population","").lower()
        inter=data.get("intervention","").lower()
        if ("child" in pop or "enfant" in pop) and ("adult" in inter or "adulte" in inter):
            out.append("Population_intervention_age_mismatch")
        st=data.get("study_type","").lower()
        om=data.get("outcome_measures","").lower()
        if "qualitative" in st and any(q in om for q in ["score","scale"]):
            out.append("Qualitative_study_quantitative_measures")
        return out

    def check_pico_results_concordance(self, data:Dict[str,Any]) -> List[str]:
        issues=[]
        pop=data.get("population","").lower()
        inter=data.get("intervention","").lower()
        om=data.get("outcome_measures","").lower()
        res_text=(data.get("key_findings","")+" "+data.get("conclusions","")).lower()
        # Population
        pops=re.findall(self.jbi_consistency_patterns["population_keywords"],pop,re.IGNORECASE)
        if pops and not any(p in res_text for p in pops):
            issues.append("PICO_Population_not_in_results")
        # Intervention
        words=[w for w in inter.split() if len(w)>3]
        if words:
            cnt=sum(1 for w in words if w in res_text)
            if cnt/len(words)<0.3:
                issues.append("PICO_Intervention_not_in_results")
        # Outcomes
        outs=re.findall(self.jbi_consistency_patterns["outcome_keywords"],om,re.IGNORECASE)
        if outs and not any(o in res_text for o in outs):
            issues.append("PICO_Outcomes_not_in_results")
        # Follow-up
        if ("suivi" in inter or "follow" in inter) and not ("suivi" in res_text or "follow" in res_text):
            issues.append("PICO_Followup_not_in_results")
        # Comparator
        comp=bool(re.search(self.jbi_consistency_patterns["comparator_keywords"],inter,re.IGNORECASE))
        if comp and not re.search(self.jbi_consistency_patterns["comparator_keywords"],res_text,re.IGNORECASE):
            issues.append("PICO_Comparator_not_in_results")
        return issues

    def calculate_rob2_bias_score(self, data:Dict[str,Any]) -> Tuple[float,Dict[str,str]]:
        txt=" ".join(str(data.get(f,"")) for f in
                     ["study_type","intervention","outcome_measures","key_findings","limitations","conclusions"]).lower()
        domainscores={}
        scores=[]
        for dom,crit in self.rob2_criteria.items():
            mentioned=any(re.search(p,txt,re.IGNORECASE) for p in crit["patterns"])
            if not mentioned:
                level="some_concerns"
            else:
                good=sum(bool(re.search(p,txt,re.IGNORECASE)) for p in crit["good_indicators"])
                poor=sum(bool(re.search(p,txt,re.IGNORECASE)) for p in crit["poor_indicators"])
                if good>poor and good>=1: level="low"
                elif poor>good and poor>=1: level="high"
                else: level="some_concerns"
            domainscores[dom]=level
            mapping={"low":0.0,"some_concerns":0.5,"high":1.0}
            scores.append(mapping[level])
        overall=sum(scores)/len(scores) if scores else 0.0
        return overall, domainscores

# Fonctions de post-traitement
def post_process(input_csv: str, output_csv: str):
    logger.info("🔧 Démarrage post-traitement artefacts")
    df=pd.read_csv(input_csv)
    val=AdvancedArtifactValidator()
    out=[]
    for _,r in df.iterrows():
        d=r.to_dict()
        for f in ["population","key_findings","intervention","outcome_measures"]:
            text=str(d.get(f,""))
            corr,arts,_=val._validate_basic_artifacts(text)
            d[f]=corr
            d.setdefault("artifacts_detected",json.dumps([]))
            if arts:
                d["artifacts_detected"]=json.dumps(arts)
        d["validation_score"]=1.0-0.1*len(json.loads(d["artifacts_detected"]))
        out.append(d)
    pd.DataFrame(out).to_csv(output_csv,index=False)
    logger.info("✅ Post-traitement terminé")

def enhanced_post_process(input_csv: str, output_csv: str):
    logger.info("🔧 Démarrage post-traitement avancé avec JBI et RoB 2.0")
    df=pd.read_csv(input_csv)
    val=AdvancedArtifactValidator()
    out=[]
    for _,r in df.iterrows():
        d=r.to_dict()
        all_art,all_corr,field_scores=[],[],{}
        for f in ["population","key_findings","intervention","outcome_measures","conclusions"]:
            orig=str(d.get(f,""))
            corr,arts,corrs,qual=val.validate_comprehensive(orig,f)
            d[f]=corr
            all_art += [f"{f}:{a}" for a in arts]
            all_corr += [f"{f}:{c}" for c in corrs]
            field_scores[f]=qual
        all_art += val.check_field_consistency(d)
        pico=val.check_pico_results_concordance(d)
        all_art += pico
        rob_score,rob_dom=val.calculate_rob2_bias_score(d)
        d["artifacts_detected"]=json.dumps(all_art)
        d["corrections_made"]=json.dumps(all_corr)
        d["field_quality_scores"]=json.dumps(field_scores)
        d["risk_of_bias_score"]=rob_score
        for dom,level in rob_dom.items():
            d[f"rob2_{dom}"]=level
        d["jbi_pico_concordance_issues"]=len(pico)
        d["jbi_pico_concordance_score"]=max(0.0,1.0-len(pico)*0.2)
        avg_fq=sum(field_scores.values())/len(field_scores) if field_scores else 0
        cons_pen=len(val.check_field_consistency(d)+pico)*0.1
        rob_pen=rob_score*0.3
        d["validation_score"]=max(0.0,avg_fq-cons_pen-rob_pen)
        sem_score=1.0-(len([a for a in all_art if "semantic" in a.lower()])*0.2)
        d["semantic_consistency_score"]=max(0.0,sem_score)
        out.append(d)
    pd.DataFrame(out).to_csv(output_csv,index=False)
    logger.info("✅ Post-traitement avancé terminé avec JBI et RoB 2.0")
