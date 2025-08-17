# AnalyLit V1.0.9 - Documentation README
# Plateforme d'Analyse IA de Littérature Scientifique

![AnalyLit Logo](https://img.shields.io/badge/AnalyLit-v1.0.9-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Python](https://img.shields.io/badge/python-3.11-blue)
![Docker](https://img.shields.io/badge/docker-ready-blue)

## 🧠 AnalyLit - Plateforme d'Analyse IA de Littérature Scientifique

AnalyLit est une plateforme avancée qui automatise l'analyse de la littérature scientifique biomédicale en utilisant l'intelligence artificielle. Elle permet aux chercheurs d'extraire automatiquement des informations structurées à partir d'articles scientifiques via leurs PMIDs.

### 🌟 Fonctionnalités Principales

- **Analyse IA Automatisée** : Extraction automatique d'informations structurées (type d'étude, population, intervention, résultats)
- **Pipeline Asynchrone** : Architecture worker/queue robuste avec Redis
- **Interface Web Moderne** : Interface utilisateur responsive et intuitive  
- **Intégration PubMed/PubTator** : Récupération automatique des métadonnées et annotations
- **Modèles IA Flexibles** : Support de modèles Ollama (Llama3, Mistral, etc.)
- **Temps Réel** : Suivi en direct des analyses via WebSockets
- **Export de Données** : Export des résultats en CSV/JSON
- **Monitoring Avancé** : Surveillance système et statistiques détaillées

## 🏗️ Architecture V1.0.9

### Nouvelle Architecture Worker/Redis

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Frontend      │    │   Flask Web     │    │   Worker IA     │
│   (Browser)     ├────►   Server        ├────►   (Tasks.py)    │
└─────────────────┘    └─────────────────┘    └─────────────────┘
                                │                       │
                                │      ┌─────────────────┐
                                └──────► Redis Queue    │
                                       │   & PubSub     │
                                       └─────────────────┘
                                                │
                        ┌─────────────────┐     │     ┌─────────────────┐
                        │   SQLite DB     ├─────┘─────►   Ollama IA     │
                        │  (Projects)     │           │  (Models)       │
                        └─────────────────┘           └─────────────────┘
```

### Composants Principaux

1. **server.py** - Serveur web Flask léger et réactif
2. **tasks.py** - Module de tâches IA spécialisées  
3. **worker.py** - Worker RQ dédié pour le traitement asynchrone
4. **monitor.py** - Surveillance système et Redis pubsub
5. **Redis** - Queue de tâches et système de cache
6. **Ollama** - Modèles d'IA pour l'analyse textuelle

## 🚀 Installation Rapide

### Prérequis

- Docker & Docker Compose
- 10GB d'espace disque libre
- 8GB de RAM (minimum 4GB)

### Installation Automatique

```bash
# Cloner le repository
git clone https://github.com/your-org/analylit.git
cd analylit

# Installation complète en une commande
chmod +x deploy.sh
./deploy.sh install
```

L'installation automatique :
- ✅ Vérifie les prérequis
- ✅ Configure l'environnement
- ✅ Construit les images Docker
- ✅ Lance tous les services
- ✅ Télécharge les modèles IA recommandés

### Installation Manuelle

```bash
# 1. Configuration des dossiers
mkdir -p data logs ollama_models static

# 2. Variables d'environnement
cp .env.example .env
# Modifier .env selon vos besoins

# 3. Construction et démarrage
docker-compose build
docker-compose up -d

# 4. Installation des modèles IA
docker-compose exec ollama ollama pull llama3:latest
docker-compose exec ollama ollama pull mistral:7b
```

## 📖 Utilisation

### Accès à l'Interface

- **Application principale** : http://localhost:5001
- **Interface Admin Redis** : http://localhost:8081 (avec profile admin)
- **API Health Check** : http://localhost:5001/api/health

### Workflow Typique

1. **Créer un Projet**
   ```
   Projets → Nouveau Projet → Saisir nom/description
   ```

2. **Ajouter des PMIDs**
   ```
   Extraction → Saisir/Importer PMIDs → Sélectionner modèle IA
   ```

3. **Lancer l'Analyse**
   ```
   Lancer Pipeline → Suivi temps réel → Consultation résultats
   ```

4. **Consulter les Résultats**
   ```
   Résultats → Statistiques → Détails → Export CSV/JSON
   ```

## 🛠️ Gestion avec le Script deploy.sh

### Commandes Principales

```bash
# Démarrer les services
./deploy.sh start

# Arrêter les services  
./deploy.sh stop

# Redémarrer
./deploy.sh restart

# Voir le statut
./deploy.sh status

# Consulter les logs
./deploy.sh logs [service]

# Créer une sauvegarde
./deploy.sh backup

# Restaurer une sauvegarde
./deploy.sh restore backup_file.tar.gz

# Mettre à jour
./deploy.sh update

# Installer des modèles IA
./deploy.sh models
```

### Profiles Docker Compose

```bash
# Mode production avec Nginx
docker-compose --profile production up -d

# Mode admin avec Redis Commander
docker-compose --profile admin up -d
```

## 🔧 Configuration Avancée

### Variables d'Environnement (.env)

```bash
# Application
SECRET_KEY=your-secret-key
FLASK_ENV=production

# Base de données
DATABASE_URL=sqlite:///app/projects/database.db

# Redis
REDIS_URL=redis://redis:6379/0

# Ollama
OLLAMA_BASE_URL=http://ollama:11434

# Worker
WORKER_PROCESSES=2
WORKER_TIMEOUT=300

# Monitoring
ENABLE_METRICS=true
```

### Personnalisation Docker

```yaml
# docker-compose.override.yml
version: '3.8'

services:
  web:
    environment:
      - DEBUG=true
      - LOG_LEVEL=DEBUG
    ports:
      - "5001:5001"
  
  worker:
    deploy:
      replicas: 3  # Plusieurs workers
      resources:
        limits:
          memory: 4G
```

### Configuration Ollama

```bash
# Modèles recommandés par ordre de performance
docker-compose exec ollama ollama pull llama3.1:8b-instruct-q4_K_M  # Optimal
docker-compose exec ollama ollama pull llama3:latest                 # Équilibré  
docker-compose exec ollama ollama pull mistral:7b-instruct          # Rapide

# Configuration GPU (si disponible)
# Décommenter dans docker-compose.yml:
# deploy:
#   resources:
#     reservations:
#       devices:
#         - driver: nvidia
#           count: 1
#           capabilities: [gpu]
```

## 📊 API Endpoints

### Endpoints Principaux

```
GET    /api/health              - État du système
GET    /api/projects            - Liste des projets
POST   /api/projects            - Créer un projet
GET    /api/projects/{id}       - Détails d'un projet
DELETE /api/projects/{id}       - Supprimer un projet
POST   /api/projects/{id}/run   - Lancer une analyse
GET    /api/projects/{id}/status - Statut d'une analyse
GET    /api/projects/{id}/results - Résultats d'analyse
```

### Endpoints Ollama

```
GET    /api/ollama/models       - Liste des modèles
POST   /api/ollama/pull         - Télécharger un modèle  
GET    /api/ollama/health       - État d'Ollama
```

### WebSocket Events

```javascript
// Connexion WebSocket
const socket = io('/api/socket.io');

// Écoute des mises à jour de pipeline
socket.on('pipeline_update', (data) => {
    console.log(`Projet ${data.project_id}: ${data.progress}%`);
});

// Rejoindre un projet pour les notifications
socket.emit('join_project', {project_id: 'your-project-id'});
```

## 🐛 Dépannage

### Problèmes Courants

**1. Redis inaccessible**
```bash
# Vérifier le statut
docker-compose ps redis

# Redémarrer Redis
docker-compose restart redis

# Logs Redis
docker-compose logs redis
```

**2. Worker ne démarre pas**
```bash
# Vérifier les logs
docker-compose logs worker

# Redémarrer le worker
docker-compose restart worker

# Vérifier la queue
docker-compose exec redis redis-cli LLEN rq:queue:analylit_tasks
```

**3. Ollama models manquants**
```bash
# Lister les modèles installés
docker-compose exec ollama ollama list

# Télécharger un modèle
docker-compose exec ollama ollama pull llama3:latest

# Tester Ollama
curl http://localhost:11434/api/tags
```

**4. Permissions des volumes**
```bash
# Corriger les permissions
sudo chown -R $(id -u):$(id -g) data logs ollama_models
chmod -R 755 data logs ollama_models
```

### Logs et Diagnostics

```bash
# Logs détaillés de tous les services
docker-compose logs -f

# Logs d'un service spécifique
docker-compose logs -f worker

# État détaillé du système
./deploy.sh status

# Vérification de santé via API
curl http://localhost:5001/api/health | jq
```

## 🔒 Sécurité

### Bonnes Pratiques

- **Changez la SECRET_KEY** dans le fichier .env
- **Utilisez HTTPS** en production avec des certificats SSL
- **Limitez l'accès réseau** aux ports nécessaires uniquement
- **Sauvegardez régulièrement** vos données
- **Surveillez les logs** pour détecter les anomalies

### Configuration Firewall

```bash
# Ouvrir seulement les ports nécessaires
sudo ufw allow 80/tcp    # HTTP
sudo ufw allow 443/tcp   # HTTPS  
sudo ufw deny 5001/tcp   # Flask (accès interne seulement)
sudo ufw deny 6379/tcp   # Redis (accès interne seulement)
sudo ufw deny 11434/tcp  # Ollama (accès interne seulement)
```

## 📈 Performance

### Optimisations

**Resources Docker**
```yaml
services:
  worker:
    deploy:
      resources:
        limits:
          memory: 4G
          cpus: '2.0'
  
  ollama:
    deploy:
      resources:
        limits:
          memory: 8G
          cpus: '4.0'
```

**Configuration Redis**
```bash
# Optimiser Redis pour la performance
docker-compose exec redis redis-cli CONFIG SET maxmemory-policy allkeys-lru
docker-compose exec redis redis-cli CONFIG SET save "900 1 300 10"
```

**Monitoring Performance**
```bash
# Statistiques Redis
docker-compose exec redis redis-cli INFO stats

# Utilisation CPU/Mémoire
docker stats

# Logs de performance
./deploy.sh logs worker | grep "📊\|⏱️"
```

## 🤝 Contribution

### Développement Local

```bash
# Clone et setup
git clone https://github.com/your-org/analylit.git
cd analylit

# Mode développement
docker-compose -f docker-compose.yml -f docker-compose.dev.yml up

# Tests
pytest tests/

# Linting
flake8 *.py
black *.py --check
```

### Architecture des Tests

```bash
tests/
├── unit/          # Tests unitaires
├── integration/   # Tests d'intégration
├── fixtures/      # Données de test
└── conftest.py    # Configuration pytest
```

## 📝 Changelog

### V1.0.9 - Architecture Worker/Redis (Actuelle)
- ✅ Refactorisation complète avec worker dédié
- ✅ Intégration Redis pour les queues et cache
- ✅ Monitoring temps réel via Redis pubsub
- ✅ Interface utilisateur enrichie avec statistiques
- ✅ Export CSV/JSON des résultats
- ✅ Script de déploiement automatisé
- ✅ Configuration Docker optimisée

### V1.0.8 - Interface Enrichie
- ✅ Nouveau design responsive
- ✅ Statistiques détaillées des analyses
- ✅ Système de badges et indicateurs visuels
- ✅ Modales de détails par extraction

### V1.0.7 - Pipeline Async
- ✅ Traitement asynchrone des tâches
- ✅ WebSockets pour suivi temps réel  
- ✅ Gestion d'erreurs améliorée

## 📄 Licence

Ce projet est sous licence MIT. Voir le fichier [LICENSE](LICENSE) pour plus de détails.

## 📞 Support

- **Issues GitHub** : [github.com/your-org/analylit/issues](https://github.com/your-org/analylit/issues)
- **Documentation** : [docs.analylit.com](https://docs.analylit.com)
- **Email** : support@analylit.com

---

**AnalyLit V1.0.9** - Transformez votre recherche biomédicale avec l'IA 🚀


AnalyLit V1.3.1 - Documentation READMEPlateforme d'Analyse IA de Littérature Scientifique🧠 AnalyLit - Plateforme d'Analyse IA de Littérature ScientifiqueAnalyLit est une plateforme avancée qui automatise l'analyse de la littérature scientifique biomédicale en utilisant l'intelligence artificielle. Elle permet aux chercheurs d'extraire automatiquement des informations structurées à partir d'articles scientifiques via leurs PMIDs.🌟 Fonctionnalités PrincipalesAnalyse IA Automatisée : Extraction automatique d'informations structurées.Pipeline Asynchrone : Architecture worker/queue robuste avec Redis.Interface Web Moderne : Interface utilisateur responsive et intuitive.Menu de Déploiement Interactif : Scripts simplifiés pour Windows et Linux/macOS.Temps Réel : Suivi en direct des analyses via WebSockets.Export de Données : Export des résultats en CSV/JSON.Sauvegarde & Restauration : Outils intégrés pour la gestion des données.🏗️ Architecture V1.3.1┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Frontend      │    │   Flask Web     │    │   Worker IA     │
│  (Nginx/JS)     ├────►   Server        ├────►   (RQ/Python)   │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                      │                       │
         │      ┌─────────────────┐     ┌─────────────────┐
         └──────► Redis Queue    ├─────►   Ollama IA     │
                │   & PubSub     │     │    (LLMs)       │
                └─────────────────┘     └─────────────────┘
                         │
                 ┌─────────────────┐
                 │   SQLite DB     │
                 │   (Projets)     │
                 └─────────────────┘
🚀 Installation RapidePrérequisDocker & Docker Compose10GB d'espace disque libre8GB de RAM (minimum 4GB)Installation sous WindowsAssurez-vous que Docker Desktop est en cours d'exécution.Double-cliquez sur le fichier deploy.bat.Un menu interactif s'ouvrira. Choisissez l'option 1 pour lancer l'installation complète.Suivez les instructions à l'écran.Installation sous Linux / macOS# 1. Cloner le repository
git clone https://github.com/your-org/analylit.git
cd analylit

# 2. Rendre le script exécutable (une seule fois)
chmod +x deploy.sh

# 3. Lancer l'installation
./deploy.sh install
📖 UtilisationApplication principale : http://localhost (via Nginx)Interface Admin Redis : http://localhost:8081 (avec le profil admin)🛠️ Gestion de l'ApplicationUtilisez le menu interactif de deploy.bat (Windows) ou les commandes du script deploy.sh (Linux/macOS) pour gérer votre application.Commandes Principales (deploy.sh)# Démarrer les services
./deploy.sh start

# Arrêter les services  
./deploy.sh stop

# Afficher le statut
./deploy.sh status

# Consulter les logs
./deploy.sh logs [service]

# Créer une sauvegarde
./deploy.sh backup

# Restaurer une sauvegarde
./deploy.sh restore <chemin/vers/backup.tar.gz>
📝 ChangelogV1.3.1 - Stabilisation et Documentation✅ Mise à jour de la documentation (README.md, DELIVERY.md, PRODUCTION.md).✅ Correction d'une erreur de dépendance (socketio) dans le worker.✅ Correction d'un argument obsolète (job_timeout) dans worker.py.✅ Amélioration de la robustesse des scripts de déploiement.V1.3.0 - Améliorations de Déploiement✅ Ajout d'un menu interactif pour le script deploy.bat (Windows).✅ Implémentation des fonctionnalités de sauvegarde (backup) et de restauration (restore).✅ Correction de multiples erreurs de dépendances dans les fichiers requirements.📄 LicenceCe projet est sous licence MIT.