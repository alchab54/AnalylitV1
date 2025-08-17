#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Extracteur PubTator asynchrone - VERSION OLLAMA EXCLUSIF AVANCÉE avec PRISMA Mapping
Extraction universitaire rigoureuse avec métriques contextuelles et conformité PRISMA.
Ce script gère l'extraction de données depuis PubMed (via PubTator) et leur analyse
structurée par un modèle de langage local via Ollama.
"""

import asyncio
import aiohttp
import json
import time
import logging
import re
import argparse
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from pathlib import Path
import pandas as pd

# Tente d'importer les modules partagés, sinon utilise des fallbacks.
try:
    from utils_shared import JSONParser, ValidationUtils, TextProcessor
    from prisma_mapper import PRISMAMapper
    import jsonschema
    JSONSCHEMA_AVAILABLE = True
except ImportError:
    print("WARN: Modules partagés non trouvés. Utilisation de classes de secours.")
    # Classes de secours si les modules ne sont pas trouvés
    class TextProcessor:
        @staticmethod
        def clean_text(text): return re.sub(r'\s+', ' ', text).strip()
    class JSONParser:
        @staticmethod
        def parse_llm_response(text):
            try: return json.loads(text)
            except: return {"raw_response": text}
    class ValidationUtils:
        @staticmethod
        def validate_prisma_data(data, schema=None): return True, [], 1.0
    class PRISMAMapper:
        def map_to_prisma(self, data, abstract): return {"mapped_data": data}
    JSONSCHEMA_AVAILABLE = False


logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

@dataclass
class AdvancedOllamaOnlyConfig:
    """Configuration optimisée pour Ollama exclusif avec métriques avancées et PRISMA."""
    max_concurrent_requests: int = 8
    max_requests_per_minute: int = 30
    request_timeout: int = 180
    retry_attempts: int = 3
    retry_delay: float = 2.5
    ollama_model: str = "llama3"
    quality_threshold: float = 0.6
    enable_prisma_mapping: bool = True
    validate_prisma_schema: bool = True

class AsyncRateLimiter:
    """Limiteur de taux asynchrone pour gérer les appels aux API."""
    def __init__(self, max_requests: int, time_window: int = 60):
        self.max_requests = max_requests
        self.time_window = time_window
        self.requests = []
        self.lock = asyncio.Lock()

    async def acquire(self):
        async with self.lock:
            now = time.time()
            self.requests = [t for t in self.requests if now - t < self.time_window]
            if len(self.requests) >= self.max_requests:
                wait_time = self.time_window - (now - self.requests[0])
                logger.warning(f"Rate limit atteint. Attente de {wait_time:.1f}s")
                await asyncio.sleep(wait_time)
            self.requests.append(time.time())

class AsyncPubTatorClient:
    """Client asynchrone pour l'API PubTator."""
    def __init__(self, config: AdvancedOllamaOnlyConfig):
        self.config = config
        self.rate_limiter = AsyncRateLimiter(config.max_requests_per_minute // 2) # Moins de requêtes pour PubTator
        self.session = None
        self.stats = {'success': 0, 'failed': 0, 'timeouts': 0}

    async def __aenter__(self):
        timeout = aiohttp.ClientTimeout(total=self.config.request_timeout)
        self.session = aiohttp.ClientSession(timeout=timeout)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session: await self.session.close()

    async def fetch_abstract(self, pmid: str) -> Optional[str]:
        await self.rate_limiter.acquire()
        url = f"https://www.ncbi.nlm.nih.gov/research/pubtator-api/publications/export/pubtator?pmids={pmid}"
        for attempt in range(self.config.retry_attempts):
            try:
                async with self.session.get(url) as resp:
                    if resp.status == 200:
                        text = await resp.text()
                        abstract = self._parse_pubtator_content(text, pmid)
                        if abstract:
                            self.stats['success'] += 1
                            return TextProcessor.clean_text(abstract)
            except asyncio.TimeoutError:
                self.stats['timeouts'] += 1
            except Exception as e:
                logger.error(f"Erreur PubTator pour PMID {pmid}: {e}")
            await asyncio.sleep(self.config.retry_delay * (2 ** attempt))
        self.stats['failed'] += 1
        return None

    def _parse_pubtator_content(self, content: str, pmid: str) -> Optional[str]:
        title_match = re.search(rf'^{pmid}\|t\|(.*?)$', content, re.MULTILINE)
        abstract_match = re.search(rf'^{pmid}\|a\|(.*?)$', content, re.MULTILINE)
        title = title_match.group(1) if title_match else ""
        abstract = abstract_match.group(1) if abstract_match else ""
        return f"{title}. {abstract}".strip() if title or abstract else None

class AdvancedOllamaOnlyExtractor:
    """Extracteur utilisant Ollama avec des prompts structurés et une validation PRISMA."""
    def __init__(self, config: AdvancedOllamaOnlyConfig):
        self.config = config
        self.rate_limiter = AsyncRateLimiter(config.max_requests_per_minute)
        self.prisma_mapper = PRISMAMapper() if config.enable_prisma_mapping else None
        self.prisma_schema = self._load_prisma_schema()
        self.stats = {'success': 0, 'failed': 0, 'quality_rejections': 0}

    def _load_prisma_schema(self):
        schema_path = Path("prisma_schema.json")
        if JSONSCHEMA_AVAILABLE and schema_path.exists():
            with open(schema_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return None

    def _get_enhanced_prompt(self) -> str:
        # Ce prompt est optimisé pour retourner une structure JSON fiable.
        return """
        Analyse le résumé scientifique suivant et extrais les informations clés en respectant STRICTEMENT le format JSON ci-dessous.
        Ne fournis AUCUN texte en dehors de l'objet JSON.

        {
          "study_identification": { "study_type": "...", "study_design": "..." },
          "eligibility_criteria": { "population": "...", "inclusion_criteria": "...", "exclusion_criteria": "..." },
          "interventions": { "intervention_group": "...", "control_group": "..." },
          "outcomes": { "primary_outcomes": "...", "secondary_outcomes": "..." },
          "results": { "outcomes_data": "..." },
          "conclusions": { "main_conclusions": "..." },
          "limitations": { "study_limitations": "..." }
        }

        Résumé à analyser :
        """

    async def extract_with_ollama(self, text: str) -> Optional[Dict[str, Any]]:
        await self.rate_limiter.acquire()
        prompt = self._get_enhanced_prompt()
        payload = {
            "model": self.config.ollama_model,
            "prompt": f"{prompt}\n\n{text}",
            "stream": False,
            "format": "json"
        }
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post("http://localhost:11434/api/generate", json=payload, timeout=self.config.request_timeout) as resp:
                    if resp.status == 200:
                        res = await resp.json()
                        parsed = JSONParser.parse_llm_response(res.get('response', ''))
                        if parsed and self._validate_quality(parsed):
                            self.stats['success'] += 1
                            return parsed
                        else:
                            self.stats['quality_rejections'] += 1
        except Exception as e:
            logger.error(f"Erreur d'extraction Ollama: {e}")
        self.stats['failed'] += 1
        return None

    def _validate_quality(self, data: Dict[str, Any]) -> bool:
        ok, _, score = ValidationUtils.validate_prisma_data(data, self.prisma_schema)
        return ok and score >= self.config.quality_threshold

class AsyncExtractionOrchestrator:
    """Orchestre le processus complet d'extraction asynchrone."""
    def __init__(self, config: AdvancedOllamaOnlyConfig):
        self.config = config
        self.results = []

    async def process_pmid(self, pmid: str, pub_client: AsyncPubTatorClient, ollama_extractor: AdvancedOllamaOnlyExtractor):
        abstract = await pub_client.fetch_abstract(pmid)
        if not abstract:
            self.results.append({'pmid': pmid, 'extraction_status': 'no_abstract'})
            return
        
        extracted_data = await ollama_extractor.extract_with_ollama(abstract)
        if not extracted_data:
            self.results.append({'pmid': pmid, 'extraction_status': 'extraction_failed'})
            return

        if self.config.enable_prisma_mapping and ollama_extractor.prisma_mapper:
            prisma_record = ollama_extractor.prisma_mapper.map_to_prisma(extracted_data, abstract)
            final_data = {**extracted_data, **prisma_record}
        else:
            final_data = extracted_data

        self.results.append({
            'pmid': pmid,
            'extraction_status': 'success',
            'abstract': abstract,
            **final_data
        })

    async def run(self, pmids: List[str], output_file: Path):
        start_time = time.time()
        async with AsyncPubTatorClient(self.config) as pub_client:
            ollama_extractor = AdvancedOllamaOnlyExtractor(self.config)
            tasks = [self.process_pmid(pmid, pub_client, ollama_extractor) for pmid in pmids]
            
            # Utilise un sémaphore pour limiter la concurrence globale
            semaphore = asyncio.Semaphore(self.config.max_concurrent_requests)
            async def run_with_semaphore(task):
                async with semaphore:
                    await task
            
            await asyncio.gather(*(run_with_semaphore(task) for task in tasks))

        # Sauvegarde des résultats
        df = pd.DataFrame(self.results)
        df.to_csv(output_file, index=False, encoding='utf-8')
        
        total_time = time.time() - start_time
        logger.info(f"Traitement terminé pour {len(pmids)} PMIDs en {total_time:.2f} secondes.")
        logger.info(f"Résultats sauvegardés dans : {output_file}")


async def main():
    parser = argparse.ArgumentParser(description="Extracteur asynchrone avec Ollama.")
    parser.add_argument("--pmids-file", type=Path, default=Path("pmid_list.txt"), help="Fichier contenant la liste des PMIDs.")
    parser.add_argument("--model", type=str, default="llama3", help="Nom du modèle Ollama à utiliser.")
    parser.add_argument("--output", type=Path, default=Path("async_extractions_results.csv"), help="Fichier de sortie pour les résultats.")
    args = parser.parse_args()

    if not args.pmids_file.exists():
        logger.error(f"Le fichier PMIDs '{args.pmids_file}' n'a pas été trouvé.")
        sys.exit(1)

    with open(args.pmids_file, 'r') as f:
        pmids = [line.strip() for line in f if line.strip().isdigit()]

    if not pmids:
        logger.error("Aucun PMID valide trouvé dans le fichier.")
        sys.exit(1)

    config = AdvancedOllamaOnlyConfig(ollama_model=args.model)
    orchestrator = AsyncExtractionOrchestrator(config)
    await orchestrator.run(pmids, args.output)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Programme interrompu par l'utilisateur.")
    except Exception as e:
        logger.critical(f"Une erreur critique est survenue: {e}")
