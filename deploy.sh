#!/bin/bash
# AnalyLit V1.3.1 - Script de Déploiement et Gestion (Linux/macOS)
# Plateforme d'Analyse IA de Littérature Scientifique

set -e

# --- Configuration ---
PROJECT_NAME="analylit"
VERSION="1.3.1"
COMPOSE_FILE="docker-compose.yml"
ENV_FILE=".env"

# --- Couleurs pour l'affichage ---
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# --- Fonctions de Logging ---
log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_success() { echo -e "${GREEN}[SUCCESS]${NC} $1"; }
log_warning() { echo -e "${YELLOW}[WARNING]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

# --- Vérification des prérequis ---
check_prerequisites() {
    log_info "Vérification des prérequis..."
    if ! command -v docker &> /dev/null; then
        log_error "Docker n'est pas installé. Veuillez l'installer avant de continuer."
    fi
    if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null; then
        log_error "Docker Compose n'est pas installé."
    fi
    if ! docker info &> /dev/null; then
        log_error "Le service Docker (daemon) ne semble pas être en cours d'exécution."
    fi
    log_success "Prérequis vérifiés."
}

# --- Création de la structure des dossiers ---
setup_directories() {
    log_info "Création de la structure des dossiers..."
    mkdir -p data logs ollama_models static backups
    chmod -R 755 data logs ollama_models static backups
    log_success "Structure des dossiers créée."
}

# --- Configuration de l'environnement ---
setup_environment() {
    log_info "Configuration de l'environnement..."
    if [ ! -f "$ENV_FILE" ]; then
        log_info "Création du fichier .env avec les valeurs par défaut..."
        SECRET_KEY=$(openssl rand -hex 32)
        cat > "$ENV_FILE" << EOF
# AnalyLit V${VERSION} - Configuration Environnement
FLASK_ENV=production
SECRET_KEY=${SECRET_KEY}
DATABASE_URL=sqlite:///app/projects/database.db
REDIS_URL=redis://redis:6379/0
OLLAMA_BASE_URL=http://ollama:11434
LOG_LEVEL=INFO
EOF
        log_success "Fichier .env créé."
    else
        log_warning "Le fichier .env existant est conservé."
    fi
}

# --- Build des images Docker ---
build_images() {
    log_info "Construction des images Docker (cela peut prendre plusieurs minutes)..."
    docker-compose build --no-cache
    log_success "Images Docker construites."
}

# --- Démarrage des services ---
start_services() {
    local profile=${1:-"production"}
    log_info "Démarrage des services AnalyLit avec le profil '$profile'..."
    network_cleanup_silent # Nettoyage préventif
    docker-compose --profile "$profile" up -d
    log_success "Services démarrés."
    wait_for_services
}

# --- Arrêt des services ---
stop_services() {
    log_info "Arrêt des services AnalyLit..."
    docker-compose down
    log_success "Services arrêtés."
}

# --- Attente de la disponibilité des services ---
wait_for_services() {
    log_info "Attente de la disponibilité des services..."
    log_info "Attente du service backend..."
    for i in {1..30}; do
        if curl -sf http://localhost:5001/api/health &> /dev/null; then
            log_success "Service backend (web) disponible."
            break
        fi
        sleep 3
    done
    if [ $i -eq 30 ]; then log_error "Le service backend n'a pas pu démarrer. Consultez les logs: ./deploy.sh logs web"; fi
    if docker-compose ps | grep -q "analylit-nginx"; then
        log_info "Attente du serveur Nginx..."
        for i in {1..10}; do
            if curl -sf http://localhost/api/health &> /dev/null; then
                log_success "Serveur Nginx disponible."
                break
            fi
            sleep 2
        done
        if [ $i -eq 10 ]; then log_error "Le serveur Nginx n'a pas démarré. Consultez les logs: ./deploy.sh logs nginx"; fi
    fi
    log_success "Tous les services sont opérationnels."
}

# --- Sauvegarde des données ---
backup_data() {
    log_info "Création d'une sauvegarde des données..."
    local backup_file="backups/analylit_backup_$(date +%Y%m%d_%H%M%S).tar.gz"
    
    log_info "Sauvegarde de la base de données Redis..."
    docker-compose exec redis redis-cli SAVE
    
    log_info "Création de l'archive: ${backup_file}"
    docker-compose run --rm --entrypoint /bin/sh backup -c "cd / && tar -czf /backups/backup.tar.gz data redis_data"
    mv backups/backup.tar.gz "${backup_file}"

    log_success "Sauvegarde créée avec succès: ${backup_file}"
}

# --- Restauration des données ---
restore_data() {
    local backup_file="$1"
    if [ -z "$backup_file" ] || [ ! -f "$backup_file" ]; then
        log_error "Fichier de sauvegarde non trouvé: '$backup_file'. Utilisation: ./deploy.sh restore chemin/vers/backup.tar.gz"
    fi

    log_warning "La restauration va arrêter et supprimer les conteneurs et volumes actuels."
    read -p "Êtes-vous sûr de vouloir continuer ? [y/N] " response
    if [[ ! "$response" =~ ^([yY][eE][sS]|[yY])$ ]]; then
        log_info "Restauration annulée."
        exit 0
    fi

    log_info "Arrêt et suppression des services et volumes existants..."
    docker-compose down -v

    log_info "Restauration des données depuis '${backup_file}'..."
    docker-compose run --rm --entrypoint /bin/sh backup -c "tar -xzf /backups/$(basename ${backup_file}) -C /"

    log_success "Données restaurées."
    start_services "production"
    log_success "Restauration terminée et services redémarrés."
}

# --- Installation des modèles Ollama ---
install_ollama_models() {
    log_info "Installation des modèles IA recommandés..."
    local models=("llama3:latest" "mistral:7b")
    for model in "${models[@]}"; do
        log_info "Téléchargement du modèle '$model'..."
        if docker-compose exec ollama ollama pull "$model"; then
            log_success "Modèle '$model' installé."
        else
            log_warning "Échec du téléchargement de '$model'."
        fi
    done
}

# --- Nettoyage des réseaux Docker ---
network_cleanup() {
    log_info "Nettoyage des réseaux Docker orphelins..."
    docker network prune -f
    log_success "Réseaux Docker nettoyés."
}

network_cleanup_silent() {
    docker network prune -f > /dev/null 2>&1
}

# --- Affichage des logs et du statut ---
show_logs() { log_info "Affichage des logs... (Ctrl+C pour arrêter)"; docker-compose logs -f "$1"; }
show_status() { log_info "Statut des services AnalyLit:"; docker-compose ps; }

# --- Menu d'aide ---
show_menu() {
    echo -e "\n${GREEN}=================================================="
    echo -e "    AnalyLit V${VERSION} - Gestionnaire de Déploiement"
    echo -e "==================================================${NC}\n"
    echo "Commandes disponibles:"
    echo "  ${YELLOW}install${NC}         - Installation complète de l'application (recommandé)."
    echo "  ${YELLOW}start [profil]${NC}    - Démarrer les services (profils: 'production', 'admin')."
    echo "  ${YELLOW}stop${NC}            - Arrêter tous les services."
    echo "  ${YELLOW}restart${NC}         - Redémarrer les services."
    echo "  ${YELLOW}status${NC}          - Afficher le statut des conteneurs."
    echo "  ${YELLOW}logs [service]${NC}    - Afficher les logs (ex: logs web)."
    echo "  ${YELLOW}models${NC}          - Installer les modèles IA recommandés."
    echo "  ${YELLOW}backup${NC}          - Créer une sauvegarde des données (SQLite + Redis)."
    echo "  ${YELLOW}restore <file>${NC}   - Restaurer les données depuis une sauvegarde."
    echo "  ${YELLOW}network-cleanup${NC} - Nettoyer les réseaux Docker."
    echo "  ${YELLOW}cleanup${NC}         - ${RED}DANGER:${NC} Arrête et supprime TOUTES les données."
    echo
}

# --- Traitement des arguments ---
case "$1" in
    install)
        check_prerequisites
        setup_directories
        setup_environment
        network_cleanup
        build_images
        start_services "production"
        install_ollama_models
        echo
        log_success "🎉 Installation terminée !"
        log_info "Accédez à l'application web via: http://localhost"
        log_info "Pour voir les logs: ./deploy.sh logs"
        ;;
    start) start_services "$2" ;;
    stop) stop_services ;;
    restart) stop_services; start_services "$2" ;;
    status) show_status ;;
    logs) show_logs "$2" ;;
    models) install_ollama_models ;;
    backup) backup_data ;;
    restore) restore_data "$2" ;;
    network-cleanup) network_cleanup ;;
    cleanup)
        read -p "$(echo -e ${RED}"ATTENTION:${NC} Action irréversible. Supprimer TOUTES les données ? [y/N] ")" response
        if [[ "$response" =~ ^([yY][eE][sS]|[yY])$ ]]; then
            log_info "Nettoyage complet en cours..."
            docker-compose down -v --rmi all
            network_cleanup
            log_success "Nettoyage terminé."
        else
            log_info "Opération annulée."
        fi
        ;;
    *) show_menu ;;
esac
