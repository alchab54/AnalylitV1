#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Module d'utilitaires partagés pour le pipeline AnalyLit.
Contient des classes pour le traitement de texte, le parsing JSON robuste
et la validation des données extraites.
"""

import json
import re
import logging
import ast
import html
from typing import Dict, Any, List, Optional

try:
    import jsonschema
    JSONSCHEMA_AVAILABLE = True
except ImportError:
    JSONSCHEMA_AVAILABLE = False

logger = logging.getLogger(__name__)

class TextProcessor:
    """Utilitaires pour le nettoyage et la manipulation de texte."""
    @staticmethod
    def clean_text(text: str) -> str:
        if not isinstance(text, str): return ""
        text = html.unescape(text)
        text = re.sub(r'[\x00-\x1f\x7f-\x9f]', ' ', text)
        return re.sub(r'\s+', ' ', text).strip()

class JSONParser:
    """Parser JSON robuste conçu pour gérer les sorties parfois imparfaites des LLMs."""
    @staticmethod
    def parse_llm_response(text: str) -> Optional[Dict[str, Any]]:
        if not isinstance(text, str) or not text.strip():
            return {"raw_response": text or ""}
        
        text = text.strip()
        # Tente de trouver un bloc JSON, souvent encadré par ```json ... ```
        match = re.search(r'```json\s*(\{.*?\})\s*```', text, re.DOTALL)
        if match:
            text = match.group(1)

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Tente de corriger des erreurs JSON communes
            try:
                corrected_text = re.sub(r",\s*([}\]])", r"\1", text) # Supprime les virgules en fin de bloc
                return json.loads(corrected_text)
            except json.JSONDecodeError:
                logger.warning("Échec du parsing JSON même après correction.")
                return {"raw_response": text}

class ValidationUtils:
    """Utilitaires pour la validation des données extraites."""
    @staticmethod
    def validate_prisma_data(data: Dict[str, Any], schema: Dict = None) -> tuple:
        if not isinstance(data, dict):
            return False, ["Le format n'est pas un dictionnaire."], 0.0
        
        errors = []
        if JSONSCHEMA_AVAILABLE and schema:
            try:
                jsonschema.validate(instance=data, schema=schema)
            except jsonschema.ValidationError as e:
                errors.append(e.message)
        
        required_fields = ["study_identification", "eligibility_criteria", "interventions", "results", "conclusions"]
        for field in required_fields:
            if not data.get(field):
                errors.append(f"Champ requis manquant: {field}")
        
        score = ValidationUtils._calculate_confidence(data)
        return (len(errors) == 0), errors, score

    @staticmethod
    def _calculate_confidence(data: Dict[str, Any]) -> float:
        if "raw_response" in data: return 0.1
        
        fields = ['study_identification', 'eligibility_criteria', 'interventions', 'outcomes', 'results', 'conclusions', 'limitations']
        present_fields = sum(1 for f in fields if data.get(f) and isinstance(data[f], dict))
        return min(1.0, present_fields / len(fields))
