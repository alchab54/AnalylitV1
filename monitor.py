#!/usr/bin/env python3
# AnalyLit V1.0.9 - Module de Monitoring
# Surveillance système et notifications via Redis pubsub

import json
import time
import threading
import logging
from typing import Dict, Any, Optional

import redis

logger = logging.getLogger(__name__)

class AnalyLitMonitor:
    """Moniteur pour les mises à jour de pipeline via Redis pubsub."""
    
    def __init__(self, redis_connection, socketio_instance=None):
        self.redis_conn = redis_connection
        self.socketio = socketio_instance
        self.pubsub = None
        self.monitoring_thread = None
        self.running = False
        
    def initialize(self):
        """Initialise le monitoring Redis pubsub."""
        try:
            self.pubsub = self.redis_conn.pubsub()
            self.pubsub.subscribe('pipeline_updates')
            logger.info("✅ Monitor connecté à Redis: redis://redis:6379/0")
            
            # Démarrage du thread d'écoute
            self.running = True
            self.monitoring_thread = threading.Thread(target=self._listen_for_updates)
            self.monitoring_thread.daemon = True
            self.monitoring_thread.start()
            
            logger.info("👂 Démarrage de l'écoute Redis pubsub")
            logger.info("🎧 Surveillance des pipelines démarrée")
            logger.info("✅ Surveillance initialisée avec succès")
            
        except Exception as e:
            logger.error(f"❌ Erreur initialisation monitor: {e}")
            raise
    
    def _listen_for_updates(self):
        """Thread d'écoute des mises à jour via Redis pubsub."""
        while self.running:
            try:
                message = self.pubsub.get_message(timeout=1.0)
                if message and message['type'] == 'message':
                    try:
                        data = json.loads(message['data'])
                        self._handle_pipeline_update(data)
                    except json.JSONDecodeError:
                        logger.warning("⚠️ Message Redis non-JSON reçu")
                        
            except Exception as e:
                if self.running:
                    logger.error(f"❌ Erreur écoute Redis pubsub: {e}")
                    time.sleep(5)  # Attendre avant de réessayer
    
    def _handle_pipeline_update(self, update_data: Dict[str, Any]):
        """Traite une mise à jour de pipeline."""
        try:
            project_id = update_data.get('project_id')
            status = update_data.get('status', 'unknown')
            progress = update_data.get('progress', 0)
            step = update_data.get('step', 'En cours...')
            
            logger.info(f"📊 Update {project_id}: {status} - {progress}% - {step}")
            
            # Émettre via WebSocket si disponible
            if self.socketio:
                self._emit_websocket_update(project_id, update_data)
                
        except Exception as e:
            logger.error(f"❌ Erreur traitement mise à jour: {e}")
    
    def _emit_websocket_update(self, project_id: str, update_data: Dict[str, Any]):
        """Émet une mise à jour via WebSocket."""
        try:
            # CORRECTION: Émission sans broadcast=True
            self.socketio.emit('pipeline_update', update_data)
            
            # Émission spécifique pour le projet
            self.socketio.emit('pipeline_update', update_data, room=project_id)
            
            logger.debug(f"📡 WebSocket émis pour projet {project_id}")
        except Exception as e:
            logger.error(f"❌ Erreur émission WebSocket: {e}")
    
    def publish_update(self, project_id: str, status: str, progress: int = 0, 
                      step: str = "", details: Optional[Dict] = None):
        """Publie une mise à jour de pipeline."""
        try:
            update_data = {
                'project_id': project_id,
                'status': status,
                'progress': progress,
                'step': step,
                'timestamp': time.time(),
                'details': details or {}
            }
            
            self.redis_conn.publish('pipeline_updates', json.dumps(update_data))
            logger.debug(f"📤 Mise à jour publiée: {project_id} - {status}")
            
        except Exception as e:
            logger.error(f"❌ Erreur publication update: {e}")
    
    def stop(self):
        """Arrête le monitoring."""
        self.running = False
        if self.pubsub:
            try:
                self.pubsub.close()
            except:
                pass
        logger.info("🛑 Monitor arrêté")

# Instance globale du monitor
_monitor_instance = None

def initialize_monitoring(socketio_instance):
    """Initialise le système de monitoring global."""
    global _monitor_instance
    
    try:
        import redis as redis_module
        redis_url = 'redis://redis:6379/0'
        redis_conn = redis_module.from_url(redis_url)
        
        _monitor_instance = AnalyLitMonitor(redis_conn, socketio_instance)
        _monitor_instance.initialize()
        
        logger.info("✅ Monitoring system initialized")
        
    except Exception as e:
        logger.error(f"❌ Erreur initialisation monitoring: {e}")
        _monitor_instance = None

def get_monitor():
    """Récupère l'instance du monitor."""
    return _monitor_instance

def publish_pipeline_update(project_id: str, status: str, progress: int = 0,
                          step: str = "", details: Optional[Dict] = None):
    """Fonction utilitaire pour publier une mise à jour."""
    if _monitor_instance:
        _monitor_instance.publish_update(project_id, status, progress, step, details)
