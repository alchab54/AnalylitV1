#!/usr/bin/env python3
# AnalyLit V1.0.9 - Serveur Flask avec Architecture Worker/Redis
# Plateforme d'Analyse IA de Littérature Scientifique
# NOUVELLE ARCHITECTURE: Serveur web léger + Worker dédié + Redis

import eventlet
eventlet.monkey_patch()

import sys
import uuid
import json
import sqlite3
import os
import datetime
import logging
import io
from pathlib import Path
from typing import Dict, List, Any, Optional

from flask import Flask, jsonify, request, Blueprint, make_response
from flask_cors import CORS
from flask_socketio import SocketIO, emit, join_room, leave_room

import pandas as pd
import redis
from rq import Queue
from rq.job import Job

# CORRECTION: Import de la fonction de génération de discussion
from tasks import generate_discussion_ai

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/app/logs/analylit.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)

# Configuration de l'application
app = Flask(__name__)
api_bp = Blueprint('api', __name__, url_prefix='/api')
CORS(app, origins=["*"], supports_credentials=True)

# Configuration sécurisée
SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY or SECRET_KEY == 'AnalyLitSecretKey2024_V1.0.9':
    logger.warning("⚠️ ATTENTION: La SECRET_KEY n'est pas définie ou utilise une valeur par défaut.")
    if not SECRET_KEY:
        SECRET_KEY = 'dev-key-insecure'

app.config['SECRET_KEY'] = SECRET_KEY
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

# Configuration Socket.IO
try:
    socketio = SocketIO(
        app,
        cors_allowed_origins="*",
        async_mode='eventlet',
        path='/api/socket.io',
        logger=True,
        engineio_logger=True
    )
    logger.info("✅ Socket.IO initialisé avec succès")
    
    from monitor import initialize_monitoring
    initialize_monitoring(socketio)
except ImportError as e:
    logger.warning(f"⚠️ Socket.IO non disponible: {e}")
    socketio = None

# Configuration Redis et RQ
try:
    REDIS_URL = os.environ.get('REDIS_URL', 'redis://redis:6379/0')
    redis_conn = redis.from_url(REDIS_URL)
    task_queue = Queue('analylit_tasks', connection=redis_conn)
    logger.info(f"✅ Redis connecté: {REDIS_URL}")
except Exception as e:
    logger.error(f"❌ Erreur connexion Redis: {e}")
    redis_conn = None
    task_queue = None

# Configuration des services
PROJECTS_DIR = Path("/app/projects")
PROJECTS_DIR.mkdir(exist_ok=True)
DATABASE_FILE = PROJECTS_DIR / "database.db"
LOGS_DIR = Path("/app/logs")
LOGS_DIR.mkdir(exist_ok=True)

# --- INITIALISATION BASE DE DONNÉES ---
def init_db():
    """Initialise la base de données avec toutes les tables nécessaires."""
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            c = conn.cursor()
            c.execute("PRAGMA journal_mode=WAL;")
            
            # Table des utilisateurs
            c.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    username TEXT UNIQUE NOT NULL,
                    email TEXT,
                    created_at TEXT DEFAULT (datetime('now')),
                    last_login TEXT
                )
            """)
            
            # Table des projets
            c.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    owner_id INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT DEFAULT (datetime('now')),
                    updated_at TEXT DEFAULT (datetime('now')),
                    status TEXT DEFAULT 'pending',
                    model_used TEXT,
                    pmids_count INTEGER DEFAULT 0,
                    extraction_status TEXT DEFAULT 'not_started',
                    results_summary TEXT,
                    job_id TEXT,
                    FOREIGN KEY(owner_id) REFERENCES users(id)
                )
            """)
            
            # Table des extractions
            c.execute("""
                CREATE TABLE IF NOT EXISTS extractions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    pmid TEXT,
                    title TEXT,
                    abstract TEXT,
                    extraction_data TEXT,
                    validation_score REAL DEFAULT 0.0,
                    created_at TEXT DEFAULT (datetime('now')),
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                )
            """)
            
            # Table des tâches de pipeline
            c.execute("""
                CREATE TABLE IF NOT EXISTS pipeline_tasks (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    job_id TEXT,
                    task_type TEXT NOT NULL,
                    status TEXT DEFAULT 'pending',
                    progress INTEGER DEFAULT 0,
                    current_step TEXT,
                    started_at TEXT,
                    completed_at TEXT,
                    error_message TEXT,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                )
            """)
            
            # Table des fichiers uploadés
            c.execute("""
                CREATE TABLE IF NOT EXISTS uploaded_files (
                    id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    file_type TEXT,
                    file_size INTEGER,
                    upload_date TEXT DEFAULT (datetime('now')),
                    processed BOOLEAN DEFAULT 0,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                )
            """)
            
            # Utilisateur par défaut
            c.execute("INSERT OR IGNORE INTO users (id, username, email) VALUES (?, ?, ?)",
                     (1, "admin", "admin@analylit.local"))
            
            conn.commit()
            logger.info("✅ Base de données initialisée avec succès")
    except Exception as e:
        logger.error(f"❌ Erreur initialisation base de données: {e}")
        raise

# --- HELPERS OLLAMA ---
def _list_ollama_models():
    """Récupère la liste des modèles Ollama avec informations détaillées."""
    try:
        OLLAMA_URL = os.environ.get('OLLAMA_BASE_URL', "http://ollama:11434")
        import requests
        response = requests.get(f'{OLLAMA_URL}/api/tags', timeout=10)
        response.raise_for_status()
        data = response.json()
        models = data.get('models', [])
        
        enriched_models = []
        for model in models:
            model_info = {
                'name': model.get('name', ''),
                'size': model.get('size', 0),
                'modified_at': model.get('modified_at', ''),
                'digest': model.get('digest', ''),
                'details': model.get('details', {}),
                'size_gb': round(model.get('size', 0) / (1024**3), 2)
            }
            enriched_models.append(model_info)
        
        names = [m['name'] for m in enriched_models if m['name']]
        return names, enriched_models
    except Exception as e:
        logger.warning(f"⚠️ Erreur récupération modèles Ollama: {e}")
        return [], []

def _get_recommended_model(available_models):
    """Détermine le modèle recommandé selon une priorité."""
    preferred_order = [
        "llama3.1:8b-instruct-q4_K_M",
        "llama3:latest",
        "llama3:8b",
        "mistral:7b-instruct",
        "llama2:latest",
        "mistral:latest"
    ]
    
    for model in preferred_order:
        if model in available_models:
            return model
    return available_models[0] if available_models else None

# --- ENDPOINTS PROJETS ---
@api_bp.route('/projects', methods=['GET', 'POST'])
def projects_route():
    """Gère la liste et la création de projets."""
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            conn.row_factory = sqlite3.Row
            
            if request.method == 'GET':
                try:
                    projects = conn.execute("""
                        SELECT p.*, u.username as owner_name,
                               COUNT(e.id) as extractions_count,
                               AVG(e.validation_score) as avg_score
                        FROM projects p
                        LEFT JOIN users u ON p.owner_id = u.id
                        LEFT JOIN extractions e ON p.id = e.project_id
                        GROUP BY p.id
                        ORDER BY p.updated_at DESC
                    """).fetchall()
                    
                    projects_list = []
                    for project in projects:
                        project_dict = dict(project)
                        project_dict['progress_percentage'] = _calculate_project_progress(project_dict['id'])
                        projects_list.append(project_dict)
                    
                    return jsonify(projects_list)
                except sqlite3.Error as db_error:
                    logger.error(f"❌ Erreur DB lors récupération projets: {db_error}")
                    return jsonify({'error': 'Erreur base de données'}), 500
                    
            elif request.method == 'POST':
                data = request.get_json()
                if not data or not isinstance(data, dict):
                    return jsonify({'error': 'Données JSON invalides'}), 400
                
                project_name = data.get('name')
                if not project_name or not isinstance(project_name, str) or not project_name.strip():
                    return jsonify({'error': 'Le nom du projet est requis et ne peut pas être vide'}), 400
                
                if len(project_name.strip()) > 200:
                    return jsonify({'error': 'Le nom du projet est trop long (max 200 caractères)'}), 400
                
                project_description = data.get('description', '')
                if len(project_description) > 1000:
                    return jsonify({'error': 'La description est trop longue (max 1000 caractères)'}), 400
                
                project_id = str(uuid.uuid4())
                current_time = datetime.datetime.now().isoformat()
                
                try:
                    cursor = conn.cursor()
                    cursor.execute("""
                        INSERT INTO projects
                        (id, name, description, owner_id, created_at, updated_at, status)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (project_id, project_name.strip(), project_description, 1,
                         current_time, current_time, 'pending'))
                    
                    conn.commit()
                    
                    (PROJECTS_DIR / project_id).mkdir(exist_ok=True)
                    
                    new_project = cursor.execute(
                        "SELECT * FROM projects WHERE id = ?", (project_id,)
                    ).fetchone()
                    
                    logger.info(f"✅ Projet créé: {project_name} ({project_id})")
                    return jsonify(dict(new_project)), 201
                    
                except sqlite3.Error as db_error:
                    logger.error(f"❌ Erreur DB lors création projet: {db_error}")
                    return jsonify({'error': 'Erreur base de données'}), 500
                    
    except Exception as e:
        logger.error(f"❌ Erreur inattendue dans projects_route: {e}")
        return jsonify({'error': 'Erreur interne du serveur'}), 500

def _calculate_project_progress(project_id: str) -> int:
    """Calcule le pourcentage de progression d'un projet."""
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            cursor = conn.cursor()
            
            project = cursor.execute(
                "SELECT status, pmids_count FROM projects WHERE id = ?",
                (project_id,)
            ).fetchone()
            
            if not project:
                return 0
                
            status = project[0]
            pmids_count = project[1] or 0
            
            if status == 'pending':
                return 0
            elif status == 'running':
                extractions_done = cursor.execute(
                    "SELECT COUNT(*) FROM extractions WHERE project_id = ?",
                    (project_id,)
                ).fetchone()[0]
                
                if pmids_count > 0:
                    return min(90, int((extractions_done / pmids_count) * 90))
                else:
                    return 45
            elif status == 'complete':
                return 100
            elif status == 'error':
                return 0
            else:
                return 0
                
    except Exception as e:
        logger.error(f"❌ Erreur calcul progression pour {project_id}: {e}")
        return 0

@api_bp.route('/projects/<project_id>', methods=['GET', 'PUT', 'DELETE'])
def project_details(project_id):
    """Gestion détaillée d'un projet spécifique."""
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            if request.method == 'GET':
                project = cursor.execute("""
                    SELECT p.*, u.username as owner_name,
                           COUNT(e.id) as extractions_count,
                           AVG(e.validation_score) as avg_validation_score
                    FROM projects p
                    LEFT JOIN users u ON p.owner_id = u.id
                    LEFT JOIN extractions e ON p.id = e.project_id
                    WHERE p.id = ?
                    GROUP BY p.id
                """, (project_id,)).fetchone()
                
                if not project:
                    return jsonify({'message': 'Projet non trouvé'}), 404
                
                project_dict = dict(project)
                project_dict['progress_percentage'] = _calculate_project_progress(project_id)
                
                recent_extractions = cursor.execute("""
                    SELECT pmid, title, validation_score, created_at
                    FROM extractions
                    WHERE project_id = ?
                    ORDER BY created_at DESC
                    LIMIT 10
                """, (project_id,)).fetchall()
                
                project_dict['recent_extractions'] = [dict(e) for e in recent_extractions]
                return jsonify(project_dict)
                
            elif request.method == 'DELETE':
                cursor.execute("DELETE FROM extractions WHERE project_id = ?", (project_id,))
                cursor.execute("DELETE FROM pipeline_tasks WHERE project_id = ?", (project_id,))
                cursor.execute("DELETE FROM uploaded_files WHERE project_id = ?", (project_id,))
                cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
                
                conn.commit()
                
                project_dir = PROJECTS_DIR / project_id
                if project_dir.exists():
                    import shutil
                    shutil.rmtree(project_dir)
                    
                logger.info(f"🗑️ Projet supprimé: {project_id}")
                return '', 204
                
    except Exception as e:
        logger.error(f"❌ Erreur dans project_details: {e}")
        return jsonify({'error': 'Erreur interne du serveur'}), 500

# --- PIPELINE AVEC WORKER (CORRECTION APPLIQUÉE) ---
@api_bp.route('/projects/<project_id>/run', methods=['POST'])
def run_project_pipeline(project_id):
    """Lance le pipeline d'extraction via le système de queue."""
    if not task_queue:
        return jsonify({'error': 'Système de queue non disponible'}), 503
    
    try:
        data = request.get_json()
        if not data or 'pmids' not in data:
            return jsonify({'error': 'PMIDs requis'}), 400
        
        pmids_input = data['pmids']
        model = data.get('model', 'llama3:latest')
        
        # Traitement des PMIDs
        if isinstance(pmids_input, str):
            pmids = [p.strip() for p in pmids_input.replace(',', '\n').split('\n') if p.strip()]
        elif isinstance(pmids_input, list):
            pmids = [str(p).strip() for p in pmids_input if str(p).strip()]
        else:
            return jsonify({'error': 'Format PMIDs invalide'}), 400
        
        # Validation des PMIDs
        valid_pmids = []
        for pmid in pmids:
            cleaned_pmid = pmid.replace('PMID:', '').strip()
            if cleaned_pmid.isdigit() and len(cleaned_pmid) >= 7:
                valid_pmids.append(cleaned_pmid)
        
        if not valid_pmids:
            return jsonify({'error': 'Aucun PMID valide trouvé'}), 400
        
        # Mise à jour du projet
        with sqlite3.connect(DATABASE_FILE) as conn:
            cursor = conn.cursor()
            project = cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not project:
                return jsonify({'error': 'Projet non trouvé'}), 404
            
            current_time = datetime.datetime.now().isoformat()
            
            # CORRECTION: Lancement de la tâche dans la queue avec job_timeout
            from tasks import run_analysis_pipeline
            job = task_queue.enqueue(
                run_analysis_pipeline,
                project_id,  # Premier argument
                valid_pmids,  # Deuxième argument
                model,       # Troisième argument
                job_timeout=3600  # CORRECTION: Utilisez job_timeout au lieu de timeout
            )
            
            # Mise à jour du projet avec le job_id
            cursor.execute("""
                UPDATE projects
                SET status = 'running', updated_at = ?, model_used = ?, pmids_count = ?, job_id = ?
                WHERE id = ?
            """, (current_time, model, len(valid_pmids), job.id, project_id))
            
            task_id = str(uuid.uuid4())
            cursor.execute("""
                INSERT INTO pipeline_tasks
                (id, project_id, job_id, task_type, status, started_at)
                VALUES (?, ?, ?, 'extraction', 'pending', ?)
            """, (task_id, project_id, job.id, current_time))
            
            conn.commit()
            
            logger.info(f"🚀 Tâche de pipeline mise en queue: {job.id} pour projet {project_id}")
            
            return jsonify({
                "status": "started",
                "message": "Pipeline lancé avec succès",
                "task_id": task_id,
                "job_id": job.id,
                "pmids_count": len(valid_pmids),
                "model": model
            })
            
    except Exception as e:
        logger.error(f"❌ Erreur dans run_project_pipeline: {e}")
        return jsonify({'error': 'Erreur interne du serveur'}), 500

# --- STATUS DU JOB ---
@api_bp.route('/projects/<project_id>/status', methods=['GET'])
def get_project_status(project_id):
    """Récupère le statut d'un projet et de son job."""
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            project = cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
            if not project:
                return jsonify({'error': 'Projet non trouvé'}), 404
            
            project_dict = dict(project)
            
            # Si il y a un job_id, récupérer le statut du job
            if project_dict.get('job_id') and task_queue:
                try:
                    job = Job.fetch(project_dict['job_id'], connection=redis_conn)
                    job_status = {
                        'id': job.id,
                        'status': job.get_status(),
                        'result': job.result,
                        'exc_info': job.exc_info,
                        'created_at': job.created_at.isoformat() if job.created_at else None,
                        'started_at': job.started_at.isoformat() if job.started_at else None,
                        'ended_at': job.ended_at.isoformat() if job.ended_at else None
                    }
                    project_dict['job_status'] = job_status
                except:
                    project_dict['job_status'] = None
            
            # Récupérer les tâches du pipeline
            tasks = cursor.execute(
                "SELECT * FROM pipeline_tasks WHERE project_id = ? ORDER BY started_at DESC LIMIT 1",
                (project_id,)
            ).fetchone()
            
            if tasks:
                project_dict['current_task'] = dict(tasks)
            
            return jsonify(project_dict)
            
    except Exception as e:
        logger.error(f"❌ Erreur dans get_project_status: {e}")
        return jsonify({'error': 'Erreur interne du serveur'}), 500

# --- ENDPOINTS OLLAMA ---
@api_bp.route('/ollama/models', methods=['GET'])
def get_ollama_models():
    """Récupère la liste des modèles Ollama."""
    try:
        names, models = _list_ollama_models()
        available = len(names) > 0
        recommended = _get_recommended_model(names)
        
        return jsonify({
            'models': names,
            'detailed_models': models,
            'recommended': recommended,
            'available': available,
            'model_count': len(models)
        })
    except Exception as e:
        logger.error(f"❌ Erreur dans get_ollama_models: {e}")
        return jsonify({
            'models': [],
            'available': False,
            'error': str(e)
        }), 500

@api_bp.route('/ollama/pull', methods=['POST'])
def pull_ollama_model():
    """Télécharge un modèle Ollama."""
    try:
        data = request.get_json()
        model = data.get('model', 'llama3:latest')
        
        if task_queue:
            from tasks import download_ollama_model
            job = task_queue.enqueue(download_ollama_model, model, job_timeout=1800)
            
            return jsonify({
                'success': True,
                'message': f'Téléchargement de {model} commencé',
                'job_id': job.id,
                'model': model
            })
        else:
            return jsonify({'success': False, 'error': 'Système de queue non disponible'}), 503
            
    except Exception as e:
        logger.error(f"❌ Erreur pull_ollama_model: {e}")
        return jsonify({'success': False, 'error': str(e)}), 500

@api_bp.route('/ollama/health', methods=['GET'])
def ollama_health():
    """Vérifie l'état de santé d'Ollama."""
    try:
        import requests
        OLLAMA_URL = os.environ.get('OLLAMA_BASE_URL', "http://ollama:11434")
        response = requests.get(f'{OLLAMA_URL}/api/tags', timeout=10)
        response.raise_for_status()
        data = response.json()
        models = data.get('models', [])
        
        return jsonify({
            'ok': True,
            'reachable': True,
            'has_models': len(models) > 0,
            'model_count': len(models),
            'models': [m.get('name', '') for m in models]
        })
    except Exception as e:
        return jsonify({'ok': False, 'reachable': False, 'error': str(e)}), 500

# --- AUTRES ENDPOINTS ---
@api_bp.route('/projects/<project_id>/results', methods=['GET'])
def get_project_results(project_id):
    """Récupère les résultats d'un projet."""
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            conn.row_factory = sqlite3.Row
            
            extractions = conn.execute(
                "SELECT * FROM extractions WHERE project_id = ? ORDER BY validation_score DESC",
                (project_id,)
            ).fetchall()
            
            # Calcul des statistiques
            total = len(extractions)
            if total > 0:
                avg_score = sum(e['validation_score'] for e in extractions) / total
                high_quality = sum(1 for e in extractions if e['validation_score'] >= 0.8)
                
                # Analyse des types d'études
                study_types = {}
                methodological_distribution = {}
                
                for extraction in extractions:
                    try:
                        data = json.loads(extraction['extraction_data'] or '{}')
                        study_type = data.get('study_type', 'Non déterminé')
                        quality = data.get('methodological_quality', 'Non évalué')
                        
                        study_types[study_type] = study_types.get(study_type, 0) + 1
                        methodological_distribution[quality] = methodological_distribution.get(quality, 0) + 1
                    except:
                        continue
                
                stats = {
                    'total': total,
                    'avg_score': avg_score,
                    'high_quality_count': high_quality,
                    'study_types': study_types,
                    'methodological_distribution': methodological_distribution
                }
            else:
                stats = {
                    'total': 0,
                    'avg_score': 0,
                    'high_quality_count': 0,
                    'study_types': {},
                    'methodological_distribution': {}
                }
            
            return jsonify({
                'extractions': [dict(e) for e in extractions],
                'stats': stats
            })
            
    except Exception as e:
        logger.error(f"❌ Erreur dans get_project_results: {e}")
        return jsonify({'error': 'Erreur interne du serveur'}), 500

# --- ENDPOINT DISCUSSION (CORRIGÉ) ---
@api_bp.route('/projects/<project_id>/discussion-draft', methods=['POST'])
def get_discussion_draft(project_id):
    """
    Lance la génération d'un brouillon de discussion via le worker RQ
    et retourne immédiatement un Job ID pour le suivi.
    """
    if not task_queue:
        return jsonify({'error': 'Le système de queue de tâches (Redis) n\'est pas disponible.'}), 503

    try:
        data = request.get_json(silent=True) or {}
        model = data.get("model", "llama3:latest")
        
        logger.info(f"📥 Mise en queue de la tâche de génération de discussion pour le projet {project_id} avec le modèle {model}")

        # CORRECTION: Lancement de la tâche en arrière-plan
        job = task_queue.enqueue(
            generate_discussion_ai,
            project_id,  # Premier argument
            model,       # Deuxième argument
            job_timeout='15m',  # Timeout de 15 minutes pour la génération
            result_ttl=86400,   # Garde le résultat pendant 24h
            description=f"Génération de discussion pour {project_id}"
        )

        return jsonify({
            "status": "queued",
            "message": "La génération de la discussion a été lancée. Le résultat sera disponible dans quelques minutes.",
            "job_id": job.id
        }), 202 # 202 Accepted: la requête est acceptée mais le traitement n'est pas terminé

    except Exception as e:
        logger.error(f"❌ Erreur critique dans get_discussion_draft pour le projet {project_id}: {e}", exc_info=True)
        return jsonify({'error': f'Erreur interne du serveur lors du lancement de la tâche : {e}'}), 500

# --- ENDPOINT POUR RÉCUPÉRER LE RÉSULTAT DE LA DISCUSSION ---
@api_bp.route('/jobs/<job_id>/result', methods=['GET'])
def get_job_result(job_id):
    """Récupère le résultat d'un job RQ (utilisé pour la discussion)."""
    try:
        job = Job.fetch(job_id, connection=redis_conn)
        
        if job.is_finished:
            return jsonify({
                'status': 'finished',
                'draft': job.result,
                'quality': 'good' if job.result and "Erreur" not in job.result else "error"
            }), 200
        elif job.is_queued or job.is_started:
            return jsonify({'status': 'processing', 'message': 'La tâche est en cours de traitement.'}), 202
        elif job.is_failed:
            return jsonify({'status': 'failed', 'error': job.exc_info or "Une erreur inconnue est survenue dans le worker."}), 500
        else:
            return jsonify({'status': job.get_status()}), 200
            
    except Exception as e:
        logger.error(f"❌ Impossible de récupérer le job {job_id}: {e}")
        return jsonify({'error': 'Job non trouvé ou expiré.'}), 404

@api_bp.route('/projects/<project_id>/export', methods=['GET'])
def export_project_data(project_id):
    """Exporte les données du projet."""
    try:
        with sqlite3.connect(DATABASE_FILE) as conn:
            conn.row_factory = sqlite3.Row
            extractions = conn.execute(
                "SELECT * FROM extractions WHERE project_id = ?", (project_id,)
            ).fetchall()
            
            if not extractions:
                return jsonify({'error': 'Aucune donnée à exporter'}), 404
            
            df = pd.DataFrame([dict(row) for row in extractions])
            
            output = io.StringIO()
            df.to_csv(output, index=False, encoding='utf-8')
            
            response = make_response(output.getvalue())
            response.headers["Content-Disposition"] = f"attachment; filename=export_{project_id}.csv"
            response.headers["Content-Type"] = "text/csv; charset=utf-8"
            
            return response
            
    except Exception as e:
        logger.error(f"❌ Erreur export projet {project_id}: {e}")
        return jsonify({'error': 'Erreur interne lors de l\'export'}), 500

# --- ENDPOINT DE SANTÉ ---
@api_bp.route('/health')
def health_check():
    """Endpoint de vérification de l'état du système."""
    try:
        db_status = 'connected'
        projects_count = 0
        
        try:
            with sqlite3.connect(DATABASE_FILE) as conn:
                cursor = conn.cursor()
                projects_count = cursor.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        except Exception:
            db_status = 'error'
        
        # Vérification Redis
        redis_status = 'connected' if redis_conn else 'unavailable'
        if redis_conn:
            try:
                redis_conn.ping()
            except:
                redis_status = 'error'
        
        # Vérification Queue
        queue_status = 'available' if task_queue else 'unavailable'
        queue_size = 0
        if task_queue:
            try:
                queue_size = len(task_queue)
            except:
                queue_status = 'error'
        
        # Vérification Ollama
        ollama_status = 'unreachable'
        try:
            import requests
            OLLAMA_URL = os.environ.get('OLLAMA_BASE_URL', "http://ollama:11434")
            response = requests.get(f'{OLLAMA_URL}/api/tags', timeout=5)
            if response.status_code == 200:
                ollama_status = 'connected'
        except Exception:
            pass
        
        return jsonify({
            'status': 'healthy',
            'timestamp': datetime.datetime.now().isoformat(),
            'version': '1.0.9',
            'components': {
                'database': db_status,
                'redis': redis_status,
                'queue': queue_status,
                'ollama': ollama_status,
                'websocket': 'available' if socketio else 'unavailable'
            },
            'statistics': {
                'projects_count': projects_count,
                'queue_size': queue_size
            }
        })
        
    except Exception as e:
        logger.error(f"❌ Erreur dans health_check: {e}")
        return jsonify({'status': 'error', 'error': str(e)}), 500

# --- WEBSOCKETS ---
if socketio:
    @socketio.on('connect')
    def handle_connect():
        logger.info(f"🔌 Client WebSocket connecté: {request.sid}")
        emit('connection_confirmed', {
            'status': 'connected',
            'server_time': datetime.datetime.now().isoformat(),
            'version': '1.0.9'
        })
    
    @socketio.on('disconnect')
    def handle_disconnect():
        logger.info(f"🔌 Client WebSocket déconnecté: {request.sid}")
    
    @socketio.on('join_project')
    def on_join_project(data):
        if 'project_id' in data:
            join_room(data['project_id'])
            logger.info(f"🏠 Client {request.sid} a rejoint le projet {data['project_id']}")
            emit('project_joined', {'project_id': data['project_id']})

# --- GESTION D'ERREURS ---
@app.errorhandler(404)
def not_found(error):
    return jsonify({
        'error': 'Endpoint non trouvé',
        'available_endpoints': [
            '/api/health', '/api/projects', '/api/ollama/models'
        ]
    }), 404

@app.errorhandler(500)
def internal_error(error):
    logger.error(f"❌ Erreur interne 500: {error}")
    return jsonify({'error': 'Erreur interne du serveur'}), 500

# --- ENREGISTREMENT DU BLUEPRINT ---
app.register_blueprint(api_bp)

# --- DÉMARRAGE ---
if __name__ == '__main__':
    try:
        init_db()
        logger.info("🚀 AnalyLit V1.0.9 Server - Architecture Worker/Redis")
        logger.info(f"📁 Dossier des projets: {PROJECTS_DIR.absolute()}")
        logger.info(f"🗃️ Base de données: {DATABASE_FILE.absolute()}")
        logger.info(f"🔴 Redis: {REDIS_URL}")
        logger.info(f"⚡ Queue: {'Disponible' if task_queue else 'Indisponible'}")
        
        if socketio:
            socketio.run(app,
                        host='0.0.0.0',
                        port=5001,
                        debug=False,
                        use_reloader=False,
                        log_output=True)
        else:
            app.run(host='0.0.0.0',
                   port=5001,
                   debug=False,
                   threaded=True)
                   
    except Exception as e:
        logger.critical(f"❌ Erreur fatale au démarrage: {e}")
        sys.exit(1)
