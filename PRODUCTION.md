# Production Deployment Guide - AnalyLit v1.0

## 🚀 Déploiement Production - Guide Complet

Ce guide couvre le déploiement de AnalyLit en production avec toutes les bonnes pratiques de sécurité, performance et monitoring.

## 📋 Prérequis Production

### Matériel Recommandé
- **CPU**: 4+ cores (Intel/AMD x64)
- **RAM**: 8+ GB (16 GB recommandé)
- **Stockage**: 50+ GB SSD
- **Réseau**: Connexion stable avec bande passante suffisante

### Logiciels Requis
- **Ubuntu 22.04 LTS** ou **CentOS 8+** (recommandé)
- **Docker 24.0+** et **Docker Compose 2.0+**
- **NGINX 1.20+** (optionnel, pour proxy additionnel)
- **Fail2ban** pour protection
- **Monitoring** (Prometheus/Grafana optionnel)

## 🔧 Configuration Production

### 1. Préparation du Serveur

```bash
# Mise à jour du système
sudo apt update && sudo apt upgrade -y

# Installation des dépendances
sudo apt install -y curl git ufw fail2ban

# Installation Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER

# Installation Docker Compose
sudo apt install docker-compose-plugin
```

### 2. Configuration Firewall

```bash
# Configuration UFW
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow ssh
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

### 3. Configuration SSL/TLS

#### Avec Let's Encrypt (Recommandé)
```bash
# Installation Certbot
sudo apt install certbot python3-certbot-nginx

# Génération certificat
sudo certbot --nginx -d votre-domaine.com
```

#### Configuration NGINX avec SSL
```nginx
# /etc/nginx/sites-available/analylit
server {
    listen 80;
    server_name votre-domaine.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name votre-domaine.com;

    ssl_certificate /etc/letsencrypt/live/votre-domaine.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/votre-domaine.com/privkey.pem;

    # Headers de sécurité
    add_header X-Frame-Options DENY;
    add_header X-Content-Type-Options nosniff;
    add_header X-XSS-Protection "1; mode=block";
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains";

    # Rate limiting
    limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;
    
    location / {
        proxy_pass http://localhost:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /api/ {
        limit_req zone=api burst=20 nodelay;
        proxy_pass http://localhost:5001/api/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # WebSocket support
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

## 📦 Fichiers de Configuration Production

### docker-compose.prod.yml
```yaml
version: '3.8'

networks:
  analylit_network:
    driver: bridge
  monitoring:
    driver: bridge

volumes:
  ollama_data:
  analylit_data:
  logs:

services:
  backend:
    build: .
    container_name: analylit_backend_prod
    restart: always
    volumes:
      - analylit_data:/app/projects
      - logs:/app/logs
    environment:
      - FLASK_ENV=production
      - SECRET_KEY=${SECRET_KEY}
      - DATABASE_URL=sqlite:///app/projects/database.db
      - OLLAMA_BASE_URL=http://ollama:11434
      - LOG_LEVEL=INFO
    networks:
      - analylit_network
    depends_on:
      - ollama
    healthcheck:
      test: ["CMD-SHELL", "curl -f http://localhost:5001/health || exit 1"]
      interval: 30s
      timeout: 10s
      retries: 5
      start_period: 40s
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"

  frontend:
    image: nginx:alpine
    container_name: analylit_frontend_prod
    restart: always
    ports:
      - "8080:80"
    volumes:
      - ./index.html:/usr/share/nginx/html/index.html:ro
      - ./style.css:/usr/share/nginx/html/style.css:ro
      - ./app.js:/usr/share/nginx/html/app.js:ro
      - ./nginx.prod.conf:/etc/nginx/conf.d/default.conf:ro
    networks:
      - analylit_network
    depends_on:
      backend:
        condition: service_healthy
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"

  ollama:
    image: ollama/ollama:latest
    container_name: analylit_ollama_prod
    restart: always
    volumes:
      - ollama_data:/root/.ollama
    ports:
      - "127.0.0.1:11434:11434"  # Bind uniquement sur localhost
    networks:
      - analylit_network
    deploy:
      resources:
        limits:
          memory: 4G
        reservations:
          memory: 2G
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"

  # Service de backup automatique
  backup:
    image: alpine:latest
    container_name: analylit_backup
    restart: "no"
    volumes:
      - analylit_data:/data:ro
      - /backup:/backup
    command: >
      sh -c "
        apk add --no-cache rsync &&
        rsync -av /data/ /backup/analylit-$(date +%Y%m%d-%H%M%S)/ &&
        find /backup -name 'analylit-*' -mtime +7 -exec rm -rf {} +
      "
    depends_on:
      - backend
    profiles:
      - backup

# Optionnel: Monitoring avec Prometheus + Grafana
  prometheus:
    image: prom/prometheus:latest
    container_name: analylit_prometheus
    restart: always
    ports:
      - "127.0.0.1:9090:9090"
    volumes:
      - ./monitoring/prometheus.yml:/etc/prometheus/prometheus.yml:ro
    networks:
      - monitoring
    profiles:
      - monitoring

  grafana:
    image: grafana/grafana:latest
    container_name: analylit_grafana
    restart: always
    ports:
      - "127.0.0.1:3000:3000"
    environment:
      - GF_SECURITY_ADMIN_PASSWORD=${GRAFANA_PASSWORD}
    volumes:
      - grafana-storage:/var/lib/grafana
    networks:
      - monitoring
    profiles:
      - monitoring

volumes:
  grafana-storage:
```

### .env.prod
```bash
# Clés secrètes - CHANGEZ CES VALEURS
SECRET_KEY=votre-cle-secrete-super-longue-et-aleatoire-ici
GRAFANA_PASSWORD=votre-mot-de-passe-grafana

# Configuration base
FLASK_ENV=production
LOG_LEVEL=INFO

# Configuration Ollama
DEFAULT_MODEL=llama3:latest
MAX_CONCURRENT_REQUESTS=4
REQUEST_TIMEOUT=300

# Sécurité
CORS_ORIGINS=https://votre-domaine.com
ALLOWED_HOSTS=votre-domaine.com,localhost
```

### nginx.prod.conf
```nginx
# Configuration NGINX optimisée pour production
server {
    listen 80;
    server_name localhost;
    
    # Sécurité
    server_tokens off;
    client_max_body_size 10M;
    
    # Logs
    access_log /var/log/nginx/analylit_access.log;
    error_log /var/log/nginx/analylit_error.log warn;
    
    # Compression
    gzip on;
    gzip_comp_level 6;
    gzip_types text/plain text/css application/json application/javascript text/javascript;
    
    root /usr/share/nginx/html;
    index index.html;

    # Headers de sécurité
    add_header X-Frame-Options DENY always;
    add_header X-Content-Type-Options nosniff always;
    add_header X-XSS-Protection "1; mode=block" always;
    
    # Cache statique
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg)$ {
        expires 1y;
        add_header Cache-Control "public, immutable";
    }

    location / {
        try_files $uri $uri/ /index.html;
    }
    
    # API avec rate limiting avancé
    location /api/ {
        # Rate limiting par IP
        limit_req zone=api burst=20 nodelay;
        
        # Rate limiting par session (si implémenté)
        # limit_req zone=api_session burst=100 nodelay;
        
        proxy_pass http://backend:5001;
        
        # Headers proxy
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Authorization $http_authorization;
        
        # WebSocket support
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        
        # Timeouts
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 300s;
        
        # Buffer settings
        proxy_buffering on;
        proxy_buffer_size 4k;
        proxy_buffers 8 4k;
    }
    
    # Status endpoint pour monitoring
    location /nginx-status {
        stub_status on;
        access_log off;
        allow 127.0.0.1;
        deny all;
    }
    
    # Protection contre les attaques communes
    location ~ /\.ht {
        deny all;
    }
    
    location ~ /\. {
        deny all;
    }
}

# Rate limiting zones
limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;
limit_req_zone $session_id zone=api_session:10m rate=100r/s;
```

## 🚀 Déploiement Production

### 1. Préparation des fichiers
```bash
# Cloner le repository
git clone [votre-repo] analylit-prod
cd analylit-prod

# Copier les fichiers de configuration
cp docker-compose.prod.yml docker-compose.yml
cp nginx.prod.conf nginx.conf
cp .env.prod .env

# Générer une clé secrète sécurisée
echo "SECRET_KEY=$(openssl rand -base64 32)" >> .env
```

### 2. Lancement production
```bash
# Build et lancement
docker-compose up -d --build

# Vérifier l'état
docker-compose ps
docker-compose logs -f

# Tests de base
curl -f http://localhost:8080
curl -f http://localhost:5001/health
```

### 3. Post-déploiement
```bash
# Télécharger le modèle IA par défaut
docker-compose exec ollama ollama pull llama3

# Configurer les backups automatiques
crontab -e
# Ajouter: 0 2 * * * cd /path/to/analylit-prod && docker-compose --profile backup run --rm backup

# Configurer le monitoring des logs
sudo systemctl enable docker
sudo systemctl enable docker-compose@analylit
```

## 📊 Monitoring et Maintenance

### Health Checks
```bash
#!/bin/bash
# Script de monitoring - /usr/local/bin/analylit-health.sh

# Vérification des services
docker-compose ps -q | xargs docker inspect --format='{{.Name}}: {{.State.Status}}'

# Vérification des endpoints
curl -f -s http://localhost:8080 > /dev/null && echo "Frontend: OK" || echo "Frontend: ERREUR"
curl -f -s http://localhost:5001/health > /dev/null && echo "Backend: OK" || echo "Backend: ERREUR"
curl -f -s http://localhost:11434/api/version > /dev/null && echo "Ollama: OK" || echo "Ollama: ERREUR"

# Utilisation disque
df -h | grep -E "/$|/var"

# Utilisation mémoire
free -h

# Logs récents d'erreurs
docker-compose logs --tail=10 | grep -i error
```

### Monitoring Automatique
```yaml
# monitoring/prometheus.yml
global:
  scrape_interval: 15s

scrape_configs:
  - job_name: 'analylit-nginx'
    static_configs:
      - targets: ['frontend:80']
    metrics_path: '/nginx-status'
    
  - job_name: 'analylit-backend'
    static_configs:
      - targets: ['backend:5001']
    metrics_path: '/health'

  - job_name: 'node-exporter'
    static_configs:
      - targets: ['node-exporter:9100']
```

### Logrotate Configuration
```bash
# /etc/logrotate.d/analylit
/var/lib/docker/containers/*/*-json.log {
    daily
    rotate 7
    compress
    delaycompress
    missingok
    notifempty
    create 0644 root root
    postrotate
        docker kill --signal=USR1 $(docker ps -q) || true
    endscript
}
```

## 🛡️ Sécurité Production

### Fail2Ban Configuration
```ini
# /etc/fail2ban/jail.d/analylit.conf
[analylit-nginx]
enabled = true
port = http,https
filter = analylit-nginx
logpath = /var/log/nginx/analylit_error.log
maxretry = 5
bantime = 3600
findtime = 600

[analylit-api]
enabled = true
port = 5001
filter = analylit-api
logpath = /var/lib/docker/containers/*/*-json.log
maxretry = 10
bantime = 1800
findtime = 300
```

### Backup Strategy
```bash
#!/bin/bash
# Script de backup automatique - /usr/local/bin/analylit-backup.sh

BACKUP_DIR="/backup/analylit"
DATE=$(date +%Y%m%d-%H%M%S)

# Créer le répertoire de backup
mkdir -p $BACKUP_DIR

# Backup base de données
docker-compose exec -T backend sqlite3 /app/projects/database.db ".backup /tmp/backup.db"
docker cp analylit_backend_prod:/tmp/backup.db $BACKUP_DIR/database-$DATE.db

# Backup volumes
docker run --rm -v analylit_analylit_data:/data:ro -v $BACKUP_DIR:/backup alpine tar czf /backup/projects-$DATE.tar.gz -C /data .

# Backup configuration
tar czf $BACKUP_DIR/config-$DATE.tar.gz docker-compose.yml nginx.conf .env

# Nettoyage (garder 30 jours)
find $BACKUP_DIR -mtime +30 -delete

# Upload vers stockage distant (optionnel)
# aws s3 sync $BACKUP_DIR s3://your-backup-bucket/analylit/
```

## 🔄 Mise à Jour Production

### Procédure de mise à jour
```bash
#!/bin/bash
# Script de mise à jour - update.sh

echo "🔄 Début de la mise à jour AnalyLit..."

# Backup avant mise à jour
./backup.sh

# Récupération des mises à jour
git pull origin main

# Build de la nouvelle version
docker-compose build --no-cache

# Arrêt graduel
docker-compose stop frontend
sleep 5
docker-compose stop backend
sleep 10

# Démarrage
docker-compose up -d

# Vérification
sleep 30
docker-compose ps
curl -f http://localhost:8080
curl -f http://localhost:5001/health

echo "✅ Mise à jour terminée"
```

### Rolling Update (Zero Downtime)
```bash
# Pour les déploiements critiques
docker-compose up -d --scale backend=2
sleep 30
docker-compose up -d --scale backend=1 --no-recreate
```

## 📈 Optimisation Performance

### Paramètres Docker
```yaml
# Dans docker-compose.yml
services:
  backend:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 4G
        reservations:
          cpus: '1'
          memory: 2G
    ulimits:
      nofile:
        soft: 65536
        hard: 65536
```

### Optimisation Ollama
```bash
# Variables d'environnement pour Ollama
OLLAMA_MAX_LOADED_MODELS=2
OLLAMA_NUM_PARALLEL=4
OLLAMA_MAX_QUEUE=512
```

### Cache Redis (Optionnel)
```yaml
  redis:
    image: redis:7-alpine
    container_name: analylit_redis
    restart: always
    command: redis-server --maxmemory 512mb --maxmemory-policy allkeys-lru
    volumes:
      - redis-data:/data
```

## 🚨 Troubleshooting Production

### Problèmes Courants

#### Service ne démarre pas
```bash
# Vérifier les logs
docker-compose logs service_name

# Vérifier les ressources
docker stats

# Vérifier la configuration
docker-compose config
```

#### Performance dégradée
```bash
# Monitoring en temps réel
docker stats
htop

# Analyse des logs d'accès
tail -f /var/log/nginx/analylit_access.log | grep -E "5[0-9]{2}"

# Profiling application
docker-compose exec backend python -m cProfile server.py
```

#### Base de données corrompue
```bash
# Réparation
docker-compose exec backend python fix_database.py

# Restauration depuis backup
docker cp backup/database-YYYYMMDD.db analylit_backend_prod:/app/projects/database.db
docker-compose restart backend
```

---

Cette configuration production offre une base robuste, sécurisée et scalable pour AnalyLit. Adaptez les paramètres selon vos besoins spécifiques et votre infrastructure.

Production Deployment Guide - AnalyLit v1.3.1🚀 Déploiement Production - Guide CompletCe guide couvre le déploiement de AnalyLit en production avec toutes les bonnes pratiques de sécurité, performance et monitoring.📋 Prérequis ProductionServeur: Ubuntu 22.04 LTS ou CentOS 8+ (recommandé).Logiciels: Docker 24.0+, Docker Compose 2.0+, NGINX, Certbot (pour SSL).Ressources: 4+ CPU Cores, 8+ GB RAM, 50+ GB SSD.🔧 Configuration ProductionCe guide suppose une configuration avec NGINX en reverse proxy pour gérer le trafic entrant et les certificats SSL.1. Préparation du ServeurMettez à jour votre système, installez Docker, Docker Compose et configurez le pare-feu (ufw) pour n'autoriser que les ports SSH (22), HTTP (80) et HTTPS (443).2. Configuration SSL/TLSUtilisez certbot pour générer un certificat SSL Let's Encrypt pour votre domaine.3. Fichiers de Configuration ProductionUtilisez les fichiers docker-compose.yml, nginx.conf et créez un fichier .env sécurisé pour la production. Assurez-vous de générer une SECRET_KEY forte.📦 Déploiement ProductionClonez le repository sur votre serveur.Créez et configurez votre fichier .env à partir de .env.example.Exécutez ./deploy.sh install pour construire et lancer les services.Configurez votre reverse proxy NGINX pour pointer vers les services Docker.🛡️ Stratégie de SauvegardeSous Linux (Recommandé)Le script ci-dessous, exécuté via une tâche cron (par exemple, tous les jours à 2h du matin), est une méthode robuste pour automatiser les sauvegardes.#!/bin/bash
# Script de backup automatique - /usr/local/bin/analylit-backup.sh

BACKUP_DIR="/backup/analylit"
DATE=$(date +%Y%m%d-%H%M%S)
PROJECT_DIR="/path/to/analylit"

# Naviguer vers le dossier du projet
cd $PROJECT_DIR

# Créer le répertoire de backup
mkdir -p $BACKUP_DIR

# Exécuter la commande de sauvegarde du script de déploiement
./deploy.sh backup

# Nettoyage (garder les 7 dernières sauvegardes)
find $BACKUP_DIR -name "analylit_backup_*.tar.gz" -type f -mtime +7 -delete

# Optionnel: Upload vers un stockage distant (ex: S3)
# aws s3 sync $BACKUP_DIR/backups s3://your-backup-bucket/analylit/
Sous WindowsPour un environnement Windows Server, vous pouvez utiliser le Planificateur de tâches (Task Scheduler) pour exécuter la commande suivante à intervalles réguliers :cd C:\Chemin\vers\AnalyLit_Project\
.\deploy.bat backup
Pensez également à mettre en place une stratégie pour nettoyer les anciennes sauvegardes et les externaliser.🔄 Mise à Jour ProductionPour mettre à jour l'application sans interruption de service majeure :Faites une sauvegarde : ./deploy.sh backup.Récupérez les dernières modifications : git pull origin main.Reconstruisez les images des services qui ont été modifiés : docker-compose build <service_name>.Redémarrez les services un par un ou utilisez docker-compose up -d pour appliquer les changements.