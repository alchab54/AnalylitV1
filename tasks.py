#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AnalyLit V1.3.1 - Module des Tâches pour RQ
CORRECTION MAJEURE: Architecture worker/Redis optimisée pour la stabilité
et la génération de discussion IA structurée conforme PRISMA 2020.

Plateforme d'Analyse IA de Littérature Scientifique
Pipeline complet d'extraction et d'analyse par IA
"""

import os
import sys
import json
import sqlite3
import logging
import requests
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import redis
import re
from urllib.parse import quote

# Configuration du logging
logging.basicConfig(
    level=logging.INFO, 
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/app/logs/tasks.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Configuration des services
PROJECTS_DIR = Path("/app/projects")
PROJECTS_DIR.mkdir(exist_ok=True)
DATABASE_FILE = PROJECTS_DIR / "database.db"
OLLAMA_URL = os.environ.get('OLLAMA_BASE_URL', "http://ollama:11434")
REDIS_URL = os.environ.get('REDIS_URL', 'redis://redis:6379/0')

# Client Redis pour pubsub
try:
    redis_conn = redis.from_url(REDIS_URL)
    logger.info("✅ Connexion Redis établie pour les tâches")
except Exception as e:
    logger.error(f"❌ Erreur connexion Redis: {e}")
    redis_conn = None

# =============================================================================
# FONCTIONS DE COMMUNICATION ET PROGRESSION
# =============================================================================

def emit_update(project_id: str, status: str, progress: int, step: str, details: str = ""):
    """Émet une mise à jour de progression via Redis pubsub."""
    try:
        if not redis_conn:
            logger.warning("⚠️ Redis non disponible pour emit_update")
            return
            
        update_data = {
            'project_id': project_id,
            'task_type': 'pipeline',
            'status': status,
            'progress': progress,
            'step': step,
            'details': details,
            'timestamp': datetime.now().isoformat(),
            'worker_id': os.getpid()
        }
        
        # Publication sur le canal des mises à jour
        redis_conn.publish('pipeline_updates', json.dumps(update_data))
        
        # Mise à jour également dans la base de données
        update_task_progress_db(project_id, status, progress, step)
        
        logger.info(f"📡 Progression émise pour {project_id}: {progress}% - {step}")
        
    except Exception as e:
        logger.error(f"❌ Erreur lors de l'émission de la progression via Redis: {e}")

def update_task_progress_db(project_id: str, status: str, progress: int, step: str):
    """Met à jour la progression dans la base de données."""
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            cursor = conn.cursor()
            
            # Mise à jour du statut du projet
            cursor.execute("""
                UPDATE projects 
                SET status = ?, updated_at = ?
                WHERE id = ?
            """, (status, datetime.now().isoformat(), project_id))
            
            # Mise à jour des tâches de pipeline
            cursor.execute("""
                UPDATE pipeline_tasks 
                SET status = ?, progress = ?
                WHERE project_id = ? AND task_type = 'extraction'
            """, (status, progress, project_id))
            
            conn.commit()
            
    except Exception as e:
        logger.error(f"❌ Erreur mise à jour DB progression: {e}")

# =============================================================================
# TÂCHE PRINCIPALE - PIPELINE D'ANALYSE IA
# =============================================================================

def run_analysis_pipeline(project_id: str, pmids: List[str], model: str):
    """
    Tâche principale du pipeline d'analyse IA.
    Exécutée par le worker RQ en arrière-plan.
    
    Args:
        project_id: ID du projet
        pmids: Liste des PMIDs à analyser
        model: Modèle Ollama à utiliser
    """
    logger.info(f"🚀 Début du pipeline d'analyse pour projet {project_id}")
    logger.info(f"📋 PMIDs à analyser: {len(pmids)}")
    logger.info(f"🤖 Modèle IA: {model}")
    
    start_time = time.time()
    
    try:
        # Phase d'initialisation
        emit_update(project_id, 'running', 5, 'Initialisation du pipeline')
        time.sleep(1)
        
        # Phase 1: Récupération des données PubMed/PubTator
        emit_update(project_id, 'running', 15, 'Récupération des métadonnées PubMed')
        pubmed_data = fetch_pubmed_metadata_batch(pmids, project_id)
        
        if not pubmed_data:
            raise Exception("Impossible de récupérer les données PubMed pour les PMIDs fournis")
        
        logger.info(f"✅ Métadonnées récupérées pour {len(pubmed_data)}/{len(pmids)} PMIDs")
        
        # Phase 2: Validation du modèle Ollama
        emit_update(project_id, 'running', 30, 'Validation du modèle IA')
        if not validate_ollama_model(model):
            raise Exception(f"Modèle Ollama {model} non disponible")
        
        # Phase 3: Analyse IA avec Ollama
        emit_update(project_id, 'running', 40, f'Analyse IA avec {model}')
        
        results = []
        total_articles = len(pubmed_data)
        successful_analyses = 0
        
        for i, article_data in enumerate(pubmed_data):
            progress = 40 + int((i / total_articles) * 45)
            emit_update(project_id, 'running', progress, 
                       f'Analyse IA - Article {i+1}/{total_articles}',
                       f"PMID: {article_data.get('pmid', 'N/A')}")
            
            try:
                analysis_result = analyze_article_with_ai(article_data, model, project_id)
                if analysis_result:
                    results.append(analysis_result)
                    save_extraction_to_db(project_id, analysis_result)
                    successful_analyses += 1
                    logger.info(f"✅ Analyse terminée pour PMID {article_data.get('pmid')}")
                else:
                    logger.warning(f"⚠️ Analyse échouée pour PMID {article_data.get('pmid')}")
                    
            except Exception as e:
                logger.error(f"❌ Erreur analyse PMID {article_data.get('pmid')}: {e}")
                continue
            
            # Pause pour éviter la surcharge
            time.sleep(0.5)
        
        # Phase 4: Calcul des statistiques
        emit_update(project_id, 'running', 90, 'Calcul des statistiques')
        stats = calculate_project_statistics(project_id)
        
        # Phase 5: Finalisation
        emit_update(project_id, 'running', 95, 'Finalisation du pipeline')
        save_project_summary(project_id, stats, successful_analyses, len(pmids))
        
        # Succès
        execution_time = round(time.time() - start_time, 2)
        final_message = f"Pipeline terminé: {successful_analyses}/{len(pmids)} analyses réussies en {execution_time}s"
        
        emit_update(project_id, 'completed', 100, 'Pipeline terminé avec succès!', final_message)
        logger.info(f"✅ {final_message}")
        
        # Publication du résultat final
        if redis_conn:
            completion_data = {
                'project_id': project_id,
                'status': 'completed',
                'successful_analyses': successful_analyses,
                'total_pmids': len(pmids),
                'execution_time': execution_time,
                'timestamp': datetime.now().isoformat()
            }
            redis_conn.publish('pipeline_completed', json.dumps(completion_data))
        
        return {
            'success': True,
            'analyses_completed': successful_analyses,
            'total_pmids': len(pmids),
            'execution_time': execution_time
        }
        
    except Exception as e:
        execution_time = round(time.time() - start_time, 2)
        error_message = f"Erreur pipeline après {execution_time}s: {str(e)}"
        
        logger.error(f"❌ {error_message}")
        emit_update(project_id, 'error', 0, 'Erreur dans le pipeline', error_message)
        
        # Mise à jour du statut d'erreur dans la DB
        try:
            with sqlite3.connect(DATABASE_FILE) as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    UPDATE projects 
                    SET status = 'error', updated_at = ?
                    WHERE id = ?
                """, (datetime.now().isoformat(), project_id))
                
                cursor.execute("""
                    UPDATE pipeline_tasks 
                    SET status = 'error', error_message = ?, completed_at = ?
                    WHERE project_id = ? AND task_type = 'extraction'
                """, (str(e), datetime.now().isoformat(), project_id))
                
                conn.commit()
        except Exception as db_error:
            logger.error(f"❌ Erreur mise à jour DB après erreur pipeline: {db_error}")
        
        return {
            'success': False,
            'error': str(e),
            'execution_time': execution_time
        }

# =============================================================================
# FONCTIONS DE RÉCUPÉRATION DE DONNÉES PUBMED
# =============================================================================

def fetch_pubmed_metadata_batch(pmids: List[str], project_id: str) -> List[Dict]:
    """
    Récupère les métadonnées PubMed pour un lot de PMIDs via PubTator3 API.
    
    Args:
        pmids: Liste des PMIDs
        project_id: ID du projet pour les logs
        
    Returns:
        Liste des données d'articles avec titre, abstract, etc.
    """
    logger.info(f"📡 Récupération métadonnées pour {len(pmids)} PMIDs")
    
    articles_data = []
    failed_pmids = []
    
    for i, pmid in enumerate(pmids):
        try:
            # Nettoyage du PMID
            clean_pmid = clean_pmid_string(pmid)
            if not clean_pmid:
                failed_pmids.append(pmid)
                continue
            
            # Progression
            if i % 5 == 0:  # Mise à jour tous les 5 PMIDs
                progress = 15 + int((i / len(pmids)) * 15)
                emit_update(project_id, 'running', progress, 
                           f'Récupération métadonnées - {i+1}/{len(pmids)}')
            
            # Récupération via PubTator3
            article_data = fetch_single_pmid_data(clean_pmid)
            
            if article_data:
                articles_data.append(article_data)
                logger.debug(f"✅ Métadonnées récupérées pour PMID {clean_pmid}")
            else:
                failed_pmids.append(pmid)
                logger.warning(f"⚠️ Pas de données pour PMID {clean_pmid}")
            
            # Rate limiting pour éviter la surcharge de l'API
            time.sleep(0.3)
            
        except Exception as e:
            logger.error(f"❌ Erreur récupération PMID {pmid}: {e}")
            failed_pmids.append(pmid)
            continue
    
    logger.info(f"📊 Récupération terminée: {len(articles_data)} réussies, {len(failed_pmids)} échouées")
    
    if failed_pmids:
        logger.warning(f"⚠️ PMIDs échoués: {failed_pmids[:10]}{'...' if len(failed_pmids) > 10 else ''}")
    
    return articles_data

def fetch_single_pmid_data(pmid: str) -> Optional[Dict]:
    """
    Récupère les données d'un seul PMID via PubTator3 API.
    
    Args:
        pmid: PMID nettoyé
        
    Returns:
        Dictionnaire avec les données de l'article ou None
    """
    try:
        # URL PubTator3 API
        url = f"https://www.ncbi.nlm.nih.gov/research/pubtator-api/publications/export/pubtator?pmids={pmid}"
        
        # Requête avec timeout et retry
        response = requests.get(url, timeout=20, headers={
            'User-Agent': 'AnalyLit/1.3.1 (Research Tool; contact@analylit.org)'
        })
        
        response.raise_for_status()
        content = response.text.strip()
        
        if not content or "Error" in content:
            return None
        
        # Parsing du format PubTator
        article_data = parse_pubtator_content(content, pmid)
        
        return article_data if article_data['title'] or article_data['abstract'] else None
        
    except requests.exceptions.Timeout:
        logger.error(f"⏰ Timeout pour PMID {pmid}")
        return None
    except requests.exceptions.RequestException as e:
        logger.error(f"🌐 Erreur réseau pour PMID {pmid}: {e}")
        return None
    except Exception as e:
        logger.error(f"❌ Erreur parsing pour PMID {pmid}: {e}")
        return None

def parse_pubtator_content(content: str, pmid: str) -> Dict:
    """
    Parse le contenu au format PubTator pour extraire titre et abstract.
    
    Args:
        content: Contenu brut de l'API PubTator
        pmid: PMID pour référence
        
    Returns:
        Dictionnaire avec titre, abstract, etc.
    """
    article_data = {
        'pmid': pmid,
        'title': '',
        'abstract': '',
        'authors': '',
        'journal': '',
        'publication_date': '',
        'doi': '',
        'retrieved_at': datetime.now().isoformat()
    }
    
    try:
        lines = content.split('\n')
        
        for line in lines:
            line = line.strip()
            
            # Format: PMID|t|Title
            if '|t|' in line:
                parts = line.split('|t|', 1)
                if len(parts) > 1:
                    article_data['title'] = parts[1].strip()
            
            # Format: PMID|a|Abstract
            elif '|a|' in line:
                parts = line.split('|a|', 1)
                if len(parts) > 1:
                    article_data['abstract'] = parts[1].strip()
        
        # Nettoyage et validation
        article_data['title'] = clean_text(article_data['title'])
        article_data['abstract'] = clean_text(article_data['abstract'])
        
    except Exception as e:
        logger.error(f"❌ Erreur parsing contenu PubTator pour PMID {pmid}: {e}")
    
    return article_data

def clean_pmid_string(pmid: str) -> Optional[str]:
    """
    Nettoie et valide un PMID.
    
    Args:
        pmid: PMID brut
        
    Returns:
        PMID nettoyé ou None si invalide
    """
    if not pmid:
        return None
    
    # Suppression des préfixes courants
    cleaned = str(pmid).upper().replace('PMID:', '').replace('PMID', '').strip()
    
    # Extraction des chiffres uniquement
    numbers_only = re.sub(r'[^\d]', '', cleaned)
    
    # Validation: PMID doit avoir 7-8 chiffres
    if numbers_only and 7 <= len(numbers_only) <= 8 and numbers_only.isdigit():
        return numbers_only
    
    return None

def clean_text(text: str) -> str:
    """
    Nettoie le texte des caractères problématiques.
    
    Args:
        text: Texte brut
        
    Returns:
        Texte nettoyé
    """
    if not text:
        return ""
    
    # Suppression des caractères de contrôle et nettoyage
    cleaned = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', '', text)
    cleaned = re.sub(r'\s+', ' ', cleaned)  # Normalisation des espaces
    
    return cleaned.strip()

# =============================================================================
# FONCTIONS D'ANALYSE IA AVEC OLLAMA
# =============================================================================

def validate_ollama_model(model: str) -> bool:
    """
    Valide qu'un modèle Ollama est disponible.
    
    Args:
        model: Nom du modèle
        
    Returns:
        True si le modèle est disponible
    """
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=10)
        response.raise_for_status()
        
        models_data = response.json()
        available_models = [m.get('name', '') for m in models_data.get('models', [])]
        
        is_available = model in available_models
        logger.info(f"🔍 Validation modèle {model}: {'✅ Disponible' if is_available else '❌ Indisponible'}")
        
        return is_available
        
    except Exception as e:
        logger.error(f"❌ Erreur validation modèle {model}: {e}")
        return False

def analyze_article_with_ai(article_data: Dict, model: str, project_id: str) -> Optional[Dict]:
    """
    Analyse un article avec Ollama IA.
    
    Args:
        article_data: Données de l'article
        model: Modèle Ollama
        project_id: ID du projet
        
    Returns:
        Résultat d'analyse ou None si échec
    """
    try:
        pmid = article_data.get('pmid', 'Unknown')
        title = article_data.get('title', '')
        abstract = article_data.get('abstract', '')
        
        if not title and not abstract:
            logger.warning(f"⚠️ Pas de contenu à analyser pour PMID {pmid}")
            return None
        
        # Construction du prompt d'analyse
        prompt = build_analysis_prompt(title, abstract, pmid)
        
        # Appel à Ollama avec retry
        analysis_response = call_ollama_api_with_retry(prompt, model, output_format="json")
        
        if not analysis_response:
            logger.error(f"❌ Pas de réponse IA pour PMID {pmid}")
            return None
        
        # Parsing et validation du JSON
        try:
            analysis_json = json.loads(analysis_response)
            
            # Validation des champs requis
            analysis_json = validate_and_enhance_analysis(analysis_json, title, abstract)
            
        except json.JSONDecodeError as e:
            logger.error(f"❌ JSON invalide pour PMID {pmid}: {e}")
            # Fallback avec structure par défaut
            analysis_json = create_fallback_analysis(analysis_response, title, abstract)
        
        # Calcul du score de validation
        validation_score = calculate_validation_score(analysis_json, title, abstract)
        
        result = {
            'pmid': pmid,
            'title': title,
            'abstract': abstract,
            'extraction_data': json.dumps(analysis_json, ensure_ascii=False, indent=2),
            'validation_score': validation_score,
            'analyzed_at': datetime.now().isoformat(),
            'model_used': model,
            'analysis_duration': 0  # Sera calculé si nécessaire
        }
        
        logger.debug(f"✅ Analyse terminée pour PMID {pmid} (score: {validation_score:.2f})")
        
        return result
        
    except Exception as e:
        logger.error(f"❌ Erreur analyse article pour PMID {pmid}: {e}")
        return None

def build_analysis_prompt(title: str, abstract: str, pmid: str) -> str:
    """
    Construit le prompt d'analyse pour Ollama.
    
    Args:
        title: Titre de l'article
        abstract: Abstract
        pmid: PMID pour référence
        
    Returns:
        Prompt formaté
    """
    prompt = f"""Analysez cet article médical et extrayez les informations suivantes au format JSON strict :

{{
    "study_type": "type d'étude (ex: RCT, Cohorte, Cas-témoin, Revue systématique, etc.)",
    "population": "population étudiée (âge, sexe, pathologie, critères d'inclusion)",
    "sample_size": "taille d'échantillon ou nombre de participants",
    "intervention": "intervention, traitement ou exposition étudiée",
    "comparison": "groupe contrôle ou comparateur",
    "primary_outcome": "critère de jugement principal",
    "results": "résultats principaux avec données chiffrées si disponibles",
    "conclusion": "conclusion principale des auteurs",
    "methodological_quality": "évaluation de la qualité méthodologique (Élevée/Modérée/Faible)",
    "keywords": ["mot-clé1", "mot-clé2", "mot-clé3"],
    "clinical_relevance": "pertinence clinique et implications pratiques"
}}

PMID: {pmid}
Titre: {title}

Abstract: {abstract}

Répondez uniquement avec le JSON valide, sans texte supplémentaire."""

    return prompt

def call_ollama_api_with_retry(prompt: str, model: str, output_format: str = "", max_retries: int = 3) -> Optional[str]:
    """
    Appel à l'API Ollama avec retry automatique.
    
    Args:
        prompt: Prompt d'analyse
        model: Modèle Ollama
        output_format: Format de sortie (json)
        max_retries: Nombre max de tentatives
        
    Returns:
        Réponse de l'IA ou None
    """
    for attempt in range(max_retries):
        try:
            response = call_ollama_api(prompt, model, output_format)
            if response:
                return response
                
        except Exception as e:
            logger.warning(f"⚠️ Tentative {attempt + 1}/{max_retries} échouée: {e}")
            if attempt < max_retries - 1:
                time.sleep(2 ** attempt)  # Backoff exponentiel
    
    logger.error(f"❌ Toutes les tentatives d'appel Ollama ont échoué pour modèle {model}")
    return None

def call_ollama_api(prompt: str, model: str, output_format: str = "") -> Optional[str]:
    """
    Appel simple à l'API Ollama.
    
    Args:
        prompt: Prompt d'analyse
        model: Modèle Ollama
        output_format: Format de sortie
        
    Returns:
        Réponse de l'IA ou None
    """
    try:
        payload = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.3,  # Plus déterministe pour l'analyse
                "top_p": 0.9,
                "num_predict": 2000,  # CORRECTION: Remplacer max_tokens par num_predict
                "stop": ["</end>"]  # Token de fin personnalisé
            }
        }
        
        if output_format == "json":
            payload["format"] = "json"
        
        response = requests.post(
            f'{OLLAMA_URL}/api/generate',
            json=payload,
            timeout=600,
            headers={'Content-Type': 'application/json'}
        )
        
        response.raise_for_status()
        result = response.json()
        
        content = result.get('response', '').strip()
        
        if not content:
            logger.warning("⚠️ Réponse Ollama vide")
            return None
        
        return content
        
    except requests.exceptions.Timeout:
        logger.error("⏰ Timeout lors de l'appel Ollama")
        return None
    except requests.exceptions.RequestException as e:
        logger.error(f"🌐 Erreur réseau Ollama: {e}")
        return None
    except Exception as e:
        logger.error(f"❌ Erreur inattendue appel Ollama: {e}")
        return None

def validate_and_enhance_analysis(analysis_json: Dict, title: str, abstract: str) -> Dict:
    """
    Valide et améliore les données d'analyse.
    
    Args:
        analysis_json: Données d'analyse brutes
        title: Titre original
        abstract: Abstract original
        
    Returns:
        Données validées et enrichies
    """
    # Champs requis avec valeurs par défaut
    required_fields = {
        'study_type': 'Non déterminé',
        'population': 'Non spécifiée',
        'sample_size': 'Non mentionnée',
        'intervention': 'Non spécifiée',
        'comparison': 'Non spécifié',
        'primary_outcome': 'Non spécifié',
        'results': 'Non détaillés',
        'conclusion': 'Non disponible',
        'methodological_quality': 'Non évaluée',
        'keywords': [],
        'clinical_relevance': 'Non évaluée'
    }
    
    # Validation et complétion
    validated = {}
    
    for field, default_value in required_fields.items():
        value = analysis_json.get(field, default_value)
        
        # Nettoyage et validation spécifique par champ
        if field == 'keywords' and not isinstance(value, list):
            value = []
        elif field in ['study_type', 'methodological_quality'] and not value:
            value = default_value
        elif isinstance(value, str):
            value = clean_text(value) or default_value
        
        validated[field] = value
    
    # Enrichissement automatique si certains champs sont vides
    if validated['conclusion'] == 'Non disponible' and abstract:
        # Tentative d'extraction simple de conclusion
        abstract_lower = abstract.lower()
        conclusion_indicators = ['conclusion', 'conclude', 'suggest', 'indicate', 'demonstrate']
        
        for indicator in conclusion_indicators:
            if indicator in abstract_lower:
                sentences = abstract.split('.')
                for sentence in sentences:
                    if indicator in sentence.lower():
                        validated['conclusion'] = sentence.strip()
                        break
                break
    
    return validated

def create_fallback_analysis(raw_response: str, title: str, abstract: str) -> Dict:
    """
    Crée une analyse de fallback quand le JSON est invalide.
    
    Args:
        raw_response: Réponse brute de l'IA
        title: Titre
        abstract: Abstract
        
    Returns:
        Structure d'analyse par défaut
    """
    return {
        'study_type': 'Non déterminé',
        'population': 'Non spécifiée',
        'sample_size': 'Non mentionnée',
        'intervention': 'Non spécifiée',
        'comparison': 'Non spécifié',
        'primary_outcome': 'Non spécifié',
        'results': 'Extraction automatique échouée',
        'conclusion': raw_response[:500] if raw_response else 'Non disponible',
        'methodological_quality': 'Non évaluée',
        'keywords': [],
        'clinical_relevance': 'Non évaluée',
        '_extraction_error': True,
        '_raw_response': raw_response[:1000]
    }

def calculate_validation_score(analysis_json: Dict, title: str, abstract: str) -> float:
    """
    Calcule un score de validation pour l'analyse.
    
    Args:
        analysis_json: Données d'analyse
        title: Titre
        abstract: Abstract
        
    Returns:
        Score entre 0 et 1
    """
    score = 0.0
    max_score = 10.0
    
    # Présence des champs principaux
    key_fields = ['study_type', 'population', 'intervention', 'conclusion']
    for field in key_fields:
        value = analysis_json.get(field, '')
        if value and value != 'Non déterminé' and value != 'Non spécifiée' and value != 'Non disponible':
            score += 2.0
    
    # Qualité de la conclusion
    conclusion = analysis_json.get('conclusion', '')
    if conclusion and len(conclusion) > 20:
        score += 1.0
    
    # Présence de mots-clés
    keywords = analysis_json.get('keywords', [])
    if keywords and len(keywords) > 0:
        score += 1.0
    
    # Pénalité pour erreurs d'extraction
    if analysis_json.get('_extraction_error'):
        score -= 2.0
    
    # Normalisation
    final_score = max(0.0, min(1.0, score / max_score))
    
    return round(final_score, 3)

# =============================================================================
# FONCTIONS DE SAUVEGARDE EN BASE DE DONNÉES
# =============================================================================

def save_extraction_to_db(project_id: str, result: Dict):
    """
    Sauvegarde une extraction en base de données.
    
    Args:
        project_id: ID du projet
        result: Résultat d'analyse
    """
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO extractions 
                (project_id, pmid, title, abstract, extraction_data, validation_score, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                project_id,
                result['pmid'],
                result['title'],
                result['abstract'],
                result['extraction_data'],
                result['validation_score'],
                result['analyzed_at']
            ))
            
            conn.commit()
            logger.debug(f"💾 Extraction sauvegardée pour PMID {result['pmid']}")
            
    except Exception as e:
        logger.error(f"❌ Erreur sauvegarde extraction PMID {result['pmid']}: {e}")

def calculate_project_statistics(project_id: str) -> Dict:
    """
    Calcule les statistiques du projet.
    
    Args:
        project_id: ID du projet
        
    Returns:
        Dictionnaire des statistiques
    """
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            cursor = conn.cursor()
            
            # Statistiques générales
            cursor.execute("""
                SELECT 
                    COUNT(*) as total,
                    AVG(validation_score) as avg_score,
                    MIN(validation_score) as min_score,
                    MAX(validation_score) as max_score
                FROM extractions 
                WHERE project_id = ?
            """, (project_id,))
            
            row = cursor.fetchone()
            total = row[0] if row else 0
            avg_score = row[1] if row and row[1] else 0
            min_score = row[2] if row and row[2] else 0
            max_score = row[3] if row and row[3] else 0
            
            # Distribution de qualité
            cursor.execute("""
                SELECT 
                    SUM(CASE WHEN validation_score >= 0.8 THEN 1 ELSE 0 END) as high_quality,
                    SUM(CASE WHEN validation_score >= 0.6 AND validation_score < 0.8 THEN 1 ELSE 0 END) as medium_quality,
                    SUM(CASE WHEN validation_score < 0.6 THEN 1 ELSE 0 END) as low_quality
                FROM extractions 
                WHERE project_id = ?
            """, (project_id,))
            
            quality_row = cursor.fetchone()
            high_quality = quality_row[0] if quality_row else 0
            medium_quality = quality_row[1] if quality_row else 0
            low_quality = quality_row[2] if quality_row else 0
            
            # Types d'études (parsing JSON)
            study_types = {}
            methodological_distribution = {}
            
            cursor.execute("""
                SELECT extraction_data FROM extractions WHERE project_id = ?
            """, (project_id,))
            
            for (extraction_data,) in cursor.fetchall():
                try:
                    data = json.loads(extraction_data)
                    
                    study_type = data.get('study_type', 'Non déterminé')
                    study_types[study_type] = study_types.get(study_type, 0) + 1
                    
                    method_quality = data.get('methodological_quality', 'Non évaluée')
                    methodological_distribution[method_quality] = methodological_distribution.get(method_quality, 0) + 1
                    
                except (json.JSONDecodeError, KeyError):
                    continue
            
            stats = {
                'total': total,
                'avg_score': round(avg_score, 3),
                'min_score': round(min_score, 3),
                'max_score': round(max_score, 3),
                'high_quality_count': high_quality,
                'medium_quality_count': medium_quality,
                'low_quality_count': low_quality,
                'study_types': study_types,
                'methodological_distribution': methodological_distribution,
                'calculated_at': datetime.now().isoformat()
            }
            
            logger.info(f"📊 Statistiques calculées pour projet {project_id}: {total} extractions")
            
            return stats
            
    except Exception as e:
        logger.error(f"❌ Erreur calcul statistiques projet {project_id}: {e}")
        return {
            'total': 0,
            'avg_score': 0,
            'error': str(e)
        }

def save_project_summary(project_id: str, stats: Dict, successful_analyses: int, total_pmids: int):
    """
    Sauvegarde le résumé final du projet.
    
    Args:
        project_id: ID du projet
        stats: Statistiques calculées
        successful_analyses: Nombre d'analyses réussies
        total_pmids: Total de PMIDs traités
    """
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            cursor = conn.cursor()
            
            # Mise à jour du projet
            summary = {
                'statistics': stats,
                'processing_summary': {
                    'total_pmids': total_pmids,
                    'successful_analyses': successful_analyses,
                    'success_rate': round((successful_analyses / total_pmids) * 100, 1) if total_pmids > 0 else 0,
                    'completed_at': datetime.now().isoformat()
                }
            }
            
            cursor.execute("""
                UPDATE projects 
                SET status = 'complete', 
                    updated_at = ?,
                    results_summary = ?
                WHERE id = ?
            """, (
                datetime.now().isoformat(),
                json.dumps(summary, ensure_ascii=False),
                project_id
            ))
            
            # Mise à jour des tâches de pipeline
            cursor.execute("""
                UPDATE pipeline_tasks 
                SET status = 'completed',
                    progress = 100,
                    completed_at = ?
                WHERE project_id = ? AND task_type = 'extraction'
            """, (
                datetime.now().isoformat(),
                project_id
            ))
            
            conn.commit()
            
            logger.info(f"💾 Résumé projet sauvegardé: {successful_analyses}/{total_pmids} analyses")
            
    except Exception as e:
        logger.error(f"❌ Erreur sauvegarde résumé projet {project_id}: {e}")

# =============================================================================
# GÉNÉRATION DE DISCUSSION IA STRUCTURÉE - FONCTION PRINCIPALE
# =============================================================================

def generate_discussion_ai(project_id: str, model: str = "llama3:latest") -> Dict:
    """
    Génère une discussion académique structurée basée sur les extractions d'un projet.
    Retourne un dictionnaire avec le résultat ou une erreur.
    """
    logger.info(f"🧠 Démarrage de la génération de discussion pour le projet {project_id} avec le modèle {model}")
    
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            conn.row_factory = sqlite3.Row
            extractions = conn.execute(
                "SELECT extraction_data, pmid FROM extractions WHERE project_id = ? AND extraction_data IS NOT NULL AND extraction_data != ''",
                (project_id,)
            ).fetchall()

        if not extractions:
            logger.warning(f"Aucune extraction valide trouvée pour le projet {project_id}.")
            return {
                "draft": "## Erreur de Génération\n\nAucune extraction de données disponible pour générer la discussion.",
                "sources_count": 0
            }

        analysis_summary = aggregate_extraction_data(extractions)
        
        if not analysis_summary['valid_extractions']:
            return {
                "draft": "## Erreur de Génération\n\nImpossible de générer une discussion : les données d'extraction sont vides ou mal formatées.",
                "sources_count": 0
            }

        prompt = build_discussion_prompt(analysis_summary, len(extractions))
        
        logger.info(f"🤖 Envoi du prompt de discussion à Ollama pour le projet {project_id}...")
        
        discussion_text = call_ollama_api_with_retry(
            prompt, 
            model, 
            output_format="",
            max_retries=2
        )

        if discussion_text:
            discussion_text = post_process_discussion(discussion_text)
            logger.info(f"✅ Discussion générée avec succès pour le projet {project_id}.")
            return {
                "draft": discussion_text,
                "sources_count": len(extractions)
            }
        else:
            logger.error(f"❌ La génération de discussion pour le projet {project_id} n'a retourné aucun texte.")
            return {
                "draft": "## Erreur de Génération\n\nLa génération par IA n'a renvoyé aucun texte. Le modèle est peut-être surchargé.",
                "sources_count": 0
            }

    except Exception as e:
        logger.error(f"❌ Erreur critique lors de la génération de la discussion pour le projet {project_id}: {e}", exc_info=True)
        return {
            "draft": f"## Erreur Serveur\n\nUne erreur est survenue : {str(e)[:200]}...",
            "sources_count": 0
        }

def aggregate_extraction_data(extractions) -> Dict:
    """
    Agrège et analyse les données d'extraction pour la génération de discussion.
    
    Args:
        extractions: Liste des extractions de la base de données
        
    Returns:
        Dictionnaire avec données agrégées et analyse
    """
    aggregated_data = {
        'valid_extractions': [],
        'study_types': {},
        'populations': [],
        'interventions': [],
        'outcomes': [],
        'conclusions': [],
        'quality_distribution': {'Élevée': 0, 'Modérée': 0, 'Faible': 0, 'Non évaluée': 0},
        'clinical_relevance_themes': [],
        'total_studies': len(extractions)
    }
    
    for row in extractions:
        try:
            data = json.loads(row["extraction_data"])
            aggregated_data['valid_extractions'].append(data)
            
            # Analyse des types d'études
            study_type = data.get('study_type', 'Non déterminé')
            aggregated_data['study_types'][study_type] = aggregated_data['study_types'].get(study_type, 0) + 1
            
            # Collecte des populations
            population = data.get('population', '')
            if population and population != 'Non spécifiée':
                aggregated_data['populations'].append(population)
            
            # Collecte des interventions
            intervention = data.get('intervention', '')
            if intervention and intervention != 'Non spécifiée':
                aggregated_data['interventions'].append(intervention)
            
            # Collecte des résultats principaux
            outcome = data.get('primary_outcome', '')
            if outcome and outcome != 'Non spécifié':
                aggregated_data['outcomes'].append(outcome)
            
            # Collecte des conclusions
            conclusion = data.get('conclusion', '')
            if conclusion and conclusion != 'Non disponible':
                aggregated_data['conclusions'].append(conclusion)
            
            # Distribution de qualité méthodologique
            quality = data.get('methodological_quality', 'Non évaluée')
            if quality in aggregated_data['quality_distribution']:
                aggregated_data['quality_distribution'][quality] += 1
            else:
                aggregated_data['quality_distribution']['Non évaluée'] += 1
            
            # Thèmes de pertinence clinique
            relevance = data.get('clinical_relevance', '')
            if relevance and relevance != 'Non évaluée':
                aggregated_data['clinical_relevance_themes'].append(relevance)
                
        except (json.JSONDecodeError, TypeError) as e:
            logger.warning(f"⚠️ Erreur de parsing d'une extraction : {e}")
            continue
    
    return aggregated_data

def build_discussion_prompt(analysis_summary: Dict, total_extractions: int) -> str:
    """
    Construit un prompt ultra-structuré pour la génération de discussion académique.
    
    Args:
        analysis_summary: Données agrégées des extractions
        total_extractions: Nombre total d'extractions
        
    Returns:
        Prompt formaté pour Ollama
    """
    # Préparation des données contextuelles
    study_types_text = ", ".join([f"{k} (n={v})" for k, v in analysis_summary['study_types'].items()])
    populations_sample = "; ".join(analysis_summary['populations'][:5])
    interventions_sample = "; ".join(analysis_summary['interventions'][:5])
    quality_summary = ", ".join([f"{k}: {v}" for k, v in analysis_summary['quality_distribution'].items() if v > 0])
    
    prompt = f"""En tant qu'expert en rédaction scientifique et spécialiste des revues systématiques (norme PRISMA 2020), rédigez une discussion académique complète et structurée pour une publication scientifique.

**CONTEXTE DE LA REVUE SYSTÉMATIQUE :**
- Nombre total d'études analysées : {total_extractions}
- Types d'études incluses : {study_types_text}
- Exemples de populations : {populations_sample}
- Exemples d'interventions : {interventions_sample}
- Distribution de qualité méthodologique : {quality_summary}

**INSTRUCTIONS STRICTES :**
- Rédigez en français académique de haute qualité, adapté à une publication dans une revue scientifique internationale.
- Utilisez **exactement** la structure Markdown ci-dessous avec les titres spécifiés.
- Basez-vous uniquement sur les données contextuelles fournies.
- Chaque section doit faire entre 150-300 mots.
- Utilisez un ton objectif et scientifique, évitez les spéculations.
- Intégrez des transitions fluides entre les sections.

**STRUCTURE OBLIGATOIRE :**

## Synthèse des Résultats Principaux

Analysez les tendances générales qui émergent des {total_extractions} études incluses dans cette revue systématique. Mettez en évidence les convergences dans les résultats, les types d'interventions les plus étudiés, et les populations cibles. Discutez de la cohérence ou de l'hétérogénéité des findings selon les types d'études.

## Comparaison avec la Littérature Existante

Situez ces résultats dans le contexte des connaissances actuelles du domaine. Mentionnez si les findings confirment, complètent ou contredisent les données de la littérature antérieure. Discutez de l'apport original de cette synthèse par rapport aux revues systématiques précédentes sur des sujets similaires.

## Qualité Méthodologique et Limitations

Évaluez la robustesse méthodologique de cette revue systématique. Analysez la distribution de qualité des études incluses ({quality_summary}). Discutez des limitations potentielles : biais de sélection, hétérogénéité des populations ou interventions, qualité variable des études primaires, et limitations des méthodes d'extraction utilisées.

## Implications Cliniques et Pratiques

Exposez la pertinence clinique des résultats obtenus. Formulez des recommandations pratiques basées sur les données synthétisées. Discutez de l'applicabilité des résultats en pratique clinique courante et des précautions à prendre dans l'interprétation des données.

## Perspectives de Recherche Future

Identifiez les lacunes dans les connaissances actuelles révélées par cette analyse. Proposez des pistes concrètes pour de futures recherches : types d'études nécessaires, populations à cibler prioritairement, aspects méthodologiques à améliorer, et questions de recherche émergentes.

## Conclusion

Synthétisez l'apport principal de cette revue systématique en 3-4 phrases percutantes. Résumez les implications principales pour la pratique et la recherche, sans exagérer la portée des résultats ni leurs limites."""

    return prompt

def post_process_discussion(discussion_text: str) -> str:
    """
    Post-traite le texte de discussion généré pour améliorer le formatage.
    
    Args:
        discussion_text: Texte brut généré par l'IA
        
    Returns:
        Texte formaté et optimisé
    """
    # Nettoyage des espaces et caractères parasites
    cleaned_text = re.sub(r'\n\s*\n\s*\n', '\n\n', discussion_text)  # Triple saut de ligne → double
    cleaned_text = re.sub(r'[ \t]+', ' ', cleaned_text)  # Espaces multiples → simple
    cleaned_text = cleaned_text.strip()
    
    # Amélioration du formatage Markdown
    # S'assurer que les titres sont bien formatés
    cleaned_text = re.sub(r'^(#{1,6})\s*(.+)$', r'\1 \2', cleaned_text, flags=re.MULTILINE)
    
    # Ajout d'espaces après les points si nécessaire
    cleaned_text = re.sub(r'\.([A-Z])', r'. \1', cleaned_text)
    
    # Ajout d'un footer de génération
    footer = f"\n\n---\n*Discussion générée automatiquement par AnalyLit V1.3.1 le {datetime.now().strftime('%d/%m/%Y à %H:%M')}*"
    
    return cleaned_text + footer

# =============================================================================
# TÂCHES AUXILIAIRES
# =============================================================================

def test_ollama_connection(model: str = "llama3:latest"):
    """
    Tâche de test de connexion Ollama.
    
    Args:
        model: Modèle à tester
        
    Returns:
        Résultat du test
    """
    logger.info(f"🧪 Test connexion Ollama avec modèle {model}")
    
    try:
        # Test de disponibilité
        if not validate_ollama_model(model):
            return {
                'success': False,
                'error': f'Modèle {model} non disponible',
                'available_models': get_available_models()
            }
        
        # Test de génération simple
        test_prompt = "Répondez simplement 'OK' pour confirmer que vous fonctionnez correctement."
        response = call_ollama_api(test_prompt, model)
        
        if response:
            logger.info(f"✅ Test Ollama réussi avec {model}")
            return {
                'success': True,
                'model': model,
                'response': response[:100],
                'test_completed_at': datetime.now().isoformat()
            }
        else:
            return {
                'success': False,
                'error': 'Pas de réponse du modèle',
                'model': model
            }
            
    except Exception as e:
        logger.error(f"❌ Erreur test Ollama: {e}")
        return {
            'success': False,
            'error': str(e),
            'model': model
        }

def get_available_models() -> List[str]:
    """
    Récupère la liste des modèles Ollama disponibles.
    
    Returns:
        Liste des noms de modèles
    """
    try:
        response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=10)
        response.raise_for_status()
        
        models_data = response.json()
        return [m.get('name', '') for m in models_data.get('models', []) if m.get('name')]
        
    except Exception as e:
        logger.error(f"❌ Erreur récupération modèles disponibles: {e}")
        return []

def download_ollama_model(model: str):
    """
    Tâche de téléchargement d'un modèle Ollama.
    
    Args:
        model: Nom du modèle à télécharger
        
    Returns:
        Résultat du téléchargement
    """
    logger.info(f"📥 Début du téléchargement du modèle {model}")
    
    try:
        payload = {"name": model}
        
        response = requests.post(
            f'{OLLAMA_URL}/api/pull',
            json=payload,
            timeout=1800,  # 30 minutes de timeout
            headers={'Content-Type': 'application/json'}
        )
        
        response.raise_for_status()
        
        logger.info(f"✅ Modèle {model} téléchargé avec succès")
        return {
            'success': True,
            'model': model,
            'message': f'Modèle {model} téléchargé avec succès',
            'downloaded_at': datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"❌ Erreur téléchargement modèle {model}: {e}")
        return {
            'success': False,
            'error': str(e),
            'model': model
        }

def cleanup_old_extractions(project_id: str, days_old: int = 30):
    """
    Tâche de nettoyage des anciennes extractions.
    
    Args:
        project_id: ID du projet (ou 'all' pour tous)
        days_old: Âge en jours pour suppression
        
    Returns:
        Nombre d'extractions supprimées
    """
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            cursor = conn.cursor()
            
            cutoff_date = datetime.now().timestamp() - (days_old * 24 * 3600)
            cutoff_iso = datetime.fromtimestamp(cutoff_date).isoformat()
            
            if project_id == 'all':
                cursor.execute("""
                    DELETE FROM extractions 
                    WHERE created_at < ?
                """, (cutoff_iso,))
            else:
                cursor.execute("""
                    DELETE FROM extractions 
                    WHERE project_id = ? AND created_at < ?
                """, (project_id, cutoff_iso))
            
            deleted_count = cursor.rowcount
            conn.commit()
            
            logger.info(f"🧹 Nettoyage terminé: {deleted_count} extractions supprimées")
            
            return {
                'success': True,
                'deleted_count': deleted_count,
                'cutoff_date': cutoff_iso
            }
            
    except Exception as e:
        logger.error(f"❌ Erreur nettoyage extractions: {e}")
        return {
            'success': False,
            'error': str(e)
        }

# =============================================================================
# FONCTIONS D'UTILITAIRES
# =============================================================================

def get_task_info():
    """
    Retourne des informations sur les tâches disponibles.
    
    Returns:
        Dictionnaire des tâches et leurs descriptions
    """
    return {
        'available_tasks': {
            'run_analysis_pipeline': {
                'description': 'Pipeline complet d\'analyse IA',
                'args': ['project_id', 'pmids', 'model'],
                'estimated_duration': '5-30 minutes selon le nombre de PMIDs'
            },
            'generate_discussion_ai': {
                'description': 'Génération de discussion académique structurée',
                'args': ['project_id', 'model'],
                'estimated_duration': '2-5 minutes selon la complexité'
            },
            'test_ollama_connection': {
                'description': 'Test de connexion et modèle Ollama',
                'args': ['model'],
                'estimated_duration': '10-30 secondes'
            },
            'download_ollama_model': {
                'description': 'Téléchargement d\'un modèle Ollama',
                'args': ['model'],
                'estimated_duration': '5-30 minutes selon la taille'
            },
            'cleanup_old_extractions': {
                'description': 'Nettoyage des anciennes extractions',
                'args': ['project_id', 'days_old'],
                'estimated_duration': '1-5 minutes'
            }
        },
        'system_info': {
            'redis_url': REDIS_URL,
            'ollama_url': OLLAMA_URL,
            'database_file': str(DATABASE_FILE),
            'worker_pid': os.getpid(),
            'available_at': datetime.now().isoformat()
        }
    }

# =============================================================================
# POINT D'ENTRÉE ET LOGGING
# =============================================================================

if __name__ == "__main__":
    logger.info("🚀 Module de tâches AnalyLit V1.3.1 chargé")
    logger.info(f"📋 Tâches disponibles: {list(get_task_info()['available_tasks'].keys())}")
    logger.info(f"🔗 Configuration: Redis={REDIS_URL}, Ollama={OLLAMA_URL}")
