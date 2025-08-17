#!/usr/bin/env python3
# AnalyLit V1.0.9 - Worker RQ
# Plateforme d'Analyse IA de Littérature Scientifique
# WORKER DÉDIÉ: Lance et gère les workers pour traiter la queue Redis

import os
import sys
import time
import signal
import logging
from pathlib import Path
from typing import Optional

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/app/logs/worker.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Configuration des services
try:
    import redis
    from rq import Worker, Queue, Connection
    from rq.job import Job
    
    REDIS_URL = os.environ.get('REDIS_URL', 'redis://redis:6379/0')
    redis_conn = redis.from_url(REDIS_URL)
    
    logger.info(f"✅ Worker configuré avec Redis: {REDIS_URL}")
    
except ImportError as e:
    logger.error(f"❌ Dépendances manquantes pour le worker: {e}")
    sys.exit(1)
except Exception as e:
    logger.error(f"❌ Erreur configuration Redis worker: {e}")
    sys.exit(1)

# Configuration des signaux pour un arrêt propre
def signal_handler(signum, frame):
    """Gestionnaire de signaux pour un arrêt propre du worker."""
    logger.info(f"🛑 Signal {signum} reçu - Arrêt propre du worker")
    sys.exit(0)

signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

class AnalyLitWorker:
    """Worker personnalisé pour AnalyLit avec gestion avancée."""
    
    def __init__(self, queue_names=['analylit_tasks'], connection=None):
        self.queue_names = queue_names
        self.connection = connection or redis_conn
        self.worker: Optional[Worker] = None
        self.is_running = False
        
    def setup_worker(self):
        """Configure le worker RQ avec les paramètres optimisés."""
        try:
            # Configuration des queues
            queues = [Queue(name, connection=self.connection) for name in self.queue_names]
            
            # Configuration du worker
            # CORRECTION: Le paramètre 'job_timeout' a été retiré car il est obsolète
            # dans cette version de RQ et doit être défini lors de la mise en file d'attente de la tâche.
            self.worker = Worker(
                queues,
                connection=self.connection,
                name=f'analylit-worker-{os.getpid()}',
                default_result_ttl=3600,  # 1 heure
                default_worker_ttl=7200,  # 2 heures  
                exception_handlers=[self.exception_handler],
                disable_default_exception_handler=True
            )
            
            logger.info(f"🔧 Worker configuré pour les queues: {self.queue_names}")
            logger.info(f"🆔 Worker ID: {self.worker.name}")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Erreur setup worker: {e}")
            return False
    
    def exception_handler(self, job, exc_type, exc_value, traceback):
        """Gestionnaire d'exceptions personnalisé."""
        logger.error(f"❌ Exception dans job {job.id}: {exc_type.__name__}: {exc_value}")
        
        # Notification d'erreur via Redis pubsub si possible
        try:
            if hasattr(job, 'kwargs') and 'project_id' in job.kwargs:
                project_id = job.kwargs['project_id']
                error_data = {
                    'project_id': project_id,
                    'status': 'error',
                    'progress': 0,
                    'step': 'Erreur dans le traitement',
                    'details': str(exc_value),
                    'job_id': job.id,
                    'timestamp': time.time()
                }
                
                import json
                self.connection.publish('pipeline_updates', json.dumps(error_data))
                
        except Exception as notify_error:
            logger.error(f"❌ Erreur notification exception: {notify_error}")
        
        return False  # Permet à RQ de marquer le job comme failed
    
    def start(self):
        """Démarre le worker."""
        if not self.setup_worker():
            logger.error("❌ Impossible de configurer le worker")
            return False
        
        self.is_running = True
        logger.info("🚀 Démarrage du worker AnalyLit")
        logger.info("💼 En attente de tâches...")
        
        try:
            # Écoute continue des tâches
            with Connection(self.connection):
                self.worker.work(
                    with_scheduler=True,
                    logging_level='INFO'
                )
                
        except KeyboardInterrupt:
            logger.info("🛑 Arrêt demandé par l'utilisateur")
        except Exception as e:
            logger.error(f"❌ Erreur dans le worker: {e}")
            return False
        finally:
            self.cleanup()
            
        return True
    
    def cleanup(self):
        """Nettoyage lors de l'arrêt."""
        logger.info("🧹 Nettoyage du worker...")
        self.is_running = False
        
        if self.worker:
            try:
                # Tentative d'arrêt propre des jobs en cours
                self.worker.register_death()
                logger.info("✅ Worker arrêté proprement")
            except Exception as e:
                logger.error(f"❌ Erreur lors du nettoyage: {e}")

def check_redis_connection(max_retries=5, retry_delay=5):
    """Vérifie la connexion Redis avec retry."""
    for attempt in range(max_retries):
        try:
            redis_conn.ping()
            logger.info(f"✅ Connexion Redis établie (tentative {attempt + 1}/{max_retries})")
            return True
        except Exception as e:
            logger.warning(f"⚠️ Tentative {attempt + 1}/{max_retries} - Redis indisponible: {e}")
            if attempt < max_retries - 1:
                logger.info(f"⏳ Attente {retry_delay}s avant nouvelle tentative...")
                time.sleep(retry_delay)
    
    logger.error("❌ Impossible de se connecter à Redis après plusieurs tentatives")
    return False

def check_dependencies():
    """Vérifie que toutes les dépendances sont disponibles."""
    required_modules = ['tasks', 'requests', 'sqlite3']
    
    for module_name in required_modules:
        try:
            __import__(module_name)
            logger.info(f"✅ Module {module_name} disponible")
        except ImportError as e:
            logger.error(f"❌ Module {module_name} manquant: {e}")
            return False
    
    # Vérification des services externes
    logger.info("🔍 Vérification des services externes...")
    
    # Test import du module tasks
    try:
        import tasks
        logger.info("✅ Module tasks importé avec succès")
    except ImportError as e:
        logger.error(f"❌ Impossible d'importer le module tasks: {e}")
        return False
    
    return True

def main():
    """Point d'entrée principal du worker."""
    logger.info("🧠 AnalyLit Worker V1.0.9 - Démarrage")
    logger.info("=" * 50)
    
    # Vérification des dépendances
    if not check_dependencies():
        logger.error("❌ Vérification des dépendances échouée")
        sys.exit(1)
    
    # Vérification de la connexion Redis
    if not check_redis_connection():
        logger.error("❌ Impossible de se connecter à Redis")
        sys.exit(1)
    
    # Initialisation et démarrage du worker
    worker = AnalyLitWorker()
    
    logger.info("🔄 Vérification des queues...")
    try:
        queue = Queue('analylit_tasks', connection=redis_conn)
        queue_size = len(queue)
        logger.info(f"📊 Queue 'analylit_tasks': {queue_size} tâche(s) en attente")
    except Exception as e:
        logger.warning(f"⚠️ Erreur vérification queue: {e}")
    
    # Démarrage du worker
    logger.info("🚀 Lancement du worker principal...")
    success = worker.start()
    
    if success:
        logger.info("✅ Worker terminé normalement")
        sys.exit(0)
    else:
        logger.error("❌ Worker terminé avec erreurs")
        sys.exit(1)

# Fonctions utilitaires pour le monitoring

def get_worker_stats():
    """Récupère les statistiques du worker."""
    try:
        from rq import Worker
        
        workers = Worker.all(connection=redis_conn)
        queue = Queue('analylit_tasks', connection=redis_conn)
        
        stats = {
            'active_workers': len(workers),
            'queue_size': len(queue),
            'failed_jobs': queue.failed_job_registry.count,
            'workers_info': []
        }
        
        for worker in workers:
            worker_info = {
                'name': worker.name,
                'state': worker.get_state(),
                'current_job': worker.get_current_job_id(),
                'last_heartbeat': worker.last_heartbeat.isoformat() if worker.last_heartbeat else None,
                'total_working_time': worker.total_working_time,
                'successful_job_count': worker.successful_job_count,
                'failed_job_count': worker.failed_job_count
            }
            stats['workers_info'].append(worker_info)
        
        return stats
        
    except Exception as e:
        logger.error(f"❌ Erreur récupération stats worker: {e}")
        return None

def cleanup_failed_jobs(max_age_hours=24):
    """Nettoie les jobs échoués anciens."""
    try:
        from rq.registry import FailedJobRegistry
        import datetime
        
        registry = FailedJobRegistry(connection=redis_conn)
        cutoff_time = datetime.datetime.now() - datetime.timedelta(hours=max_age_hours)
        
        cleaned_count = 0
        for job_id in registry.get_job_ids():
            try:
                job = Job.fetch(job_id, connection=redis_conn)
                if job.ended_at and job.ended_at < cutoff_time:
                    registry.remove(job)
                    cleaned_count += 1
            except Exception:
                continue
        
        logger.info(f"🧹 {cleaned_count} jobs échoués nettoyés")
        return cleaned_count
        
    except Exception as e:
        logger.error(f"❌ Erreur nettoyage jobs échoués: {e}")
        return 0

if __name__ == '__main__':
    main()
