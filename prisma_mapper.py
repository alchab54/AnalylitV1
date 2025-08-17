#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Module de Mapping PRISMA 2020 et JBI.
Ce script transforme les extractions JSON brutes en enregistrements structurés
conformes aux standards PRISMA et JBI, en y ajoutant des métadonnées
et des scores de qualité.
"""

import json
import re
import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

@dataclass
class PRISMARecord:
    """Représente un enregistrement PRISMA 2020 complet avec des extensions JBI."""
    # Champs PRISMA
    title: str = ""
    structured_summary: str = ""
    eligibility_criteria: str = ""
    study_characteristics: str = ""
    synthesis_results: str = ""
    limitations: str = ""
    conclusions: str = ""
    funding: str = ""
    # Extensions JBI
    jbi_context_setting: str = ""
    jbi_implementation: str = ""
    # Métadonnées
    mapping_timestamp: str = ""
    mapping_version: str = "1.1"
    original_extraction_quality: float = 0.0

class PRISMAMapper:
    """Classe pour transformer les données extraites en enregistrements PRISMA/JBI."""
    def __init__(self):
        self.stats = {'total': 0, 'successful': 0, 'failed': 0}

    def map_to_prisma(self, extracted_data: Dict[str, Any], original_abstract: str = "") -> Dict[str, Any]:
        """Transforme un dictionnaire de données extraites en un enregistrement PRISMA."""
        self.stats['total'] += 1
        try:
            record = PRISMARecord()
            
            # Mapping des sections principales
            self._map_identification(extracted_data, record)
            self._map_methods(extracted_data, record)
            self._map_characteristics(extracted_data, record)
            self._map_results(extracted_data, record)
            self._map_discussion(extracted_data, record)
            self._map_other(extracted_data, record)
            self._map_jbi_extensions(extracted_data, record)

            # Ajout des métadonnées
            record.mapping_timestamp = datetime.now().isoformat()
            record.original_extraction_quality = self._assess_extraction_quality(extracted_data)
            
            completeness = self._assess_mapping_completeness(record)
            if completeness >= 0.5:
                self.stats['successful'] += 1

            result = asdict(record)
            result['mapping_completeness_score'] = completeness
            return result
            
        except Exception as e:
            logger.error(f"Erreur de mapping PRISMA: {e}")
            self.stats['failed'] += 1
            return {'mapping_error': str(e), 'mapping_status': 'failed'}

    def _map_identification(self, data: Dict, record: PRISMARecord):
        study_id = data.get('study_identification', {})
        if isinstance(study_id, dict):
            record.title = f"{study_id.get('study_type', '')}: {study_id.get('study_design', '')}"
            record.structured_summary = self._create_structured_summary(data)

    def _map_methods(self, data: Dict, record: PRISMARecord):
        eligibility = data.get('eligibility_criteria', {})
        if isinstance(eligibility, dict):
            parts = [f"Population: {eligibility.get('population', 'N/A')}",
                     f"Inclusion: {eligibility.get('inclusion_criteria', 'N/A')}",
                     f"Exclusion: {eligibility.get('exclusion_criteria', 'N/A')}"]
            record.eligibility_criteria = "; ".join(parts)

    def _map_characteristics(self, data: Dict, record: PRISMARecord):
        chars = data.get('study_characteristics', {})
        if isinstance(chars, dict):
            record.study_characteristics = f"Taille de l'échantillon: {chars.get('sample_size', 'N/A')}"

    def _map_results(self, data: Dict, record: PRISMARecord):
        results = data.get('results', {})
        if isinstance(results, dict):
            record.synthesis_results = results.get('outcomes_data', '')

    def _map_discussion(self, data: Dict, record: PRISMARecord):
        conclusions = data.get('conclusions', {})
        if isinstance(conclusions, dict):
            record.conclusions = conclusions.get('main_conclusions', '')
        limitations = data.get('limitations', {})
        if isinstance(limitations, dict):
            record.limitations = limitations.get('study_limitations', '')

    def _map_other(self, data: Dict, record: PRISMARecord):
        funding = data.get('funding_conflicts', {})
        if isinstance(funding, dict):
            record.funding = funding.get('funding_source', '')

    def _map_jbi_extensions(self, data: Dict, record: PRISMARecord):
        eligibility = data.get('eligibility_criteria', {})
        if isinstance(eligibility, dict):
            record.jbi_context_setting = eligibility.get('setting', '')
        interventions = data.get('interventions', {})
        if isinstance(interventions, dict):
            record.jbi_implementation = interventions.get('intervention_details', '')

    def _create_structured_summary(self, data: Dict) -> str:
        parts = []
        if data.get('eligibility_criteria', {}).get('population'):
            parts.append(f"POPULATION: {data['eligibility_criteria']['population']}")
        if data.get('interventions', {}).get('intervention_group'):
            parts.append(f"INTERVENTION: {data['interventions']['intervention_group']}")
        if data.get('results', {}).get('outcomes_data'):
            parts.append(f"RÉSULTATS: {data['results']['outcomes_data']}")
        return " | ".join(parts)

    def _assess_extraction_quality(self, data: Dict) -> float:
        main_sections = ['study_identification', 'eligibility_criteria', 'interventions', 'results', 'conclusions']
        filled_sections = sum(1 for section in main_sections if data.get(section) and isinstance(data[section], dict))
        return filled_sections / len(main_sections)

    def _assess_mapping_completeness(self, record: PRISMARecord) -> float:
        essential_fields = ['title', 'structured_summary', 'eligibility_criteria', 'synthesis_results', 'conclusions']
        filled_essential = sum(1 for field in essential_fields if getattr(record, field))
        return filled_essential / len(essential_fields)
