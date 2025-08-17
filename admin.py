#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
AnalyLit - Utilitaire de Maintenance et Administration
Version 1.0 - Outils administrateur complets
VERSION CORRIGÉE AVEC LE BON SCHÉMA DE BASE DE DONNÉES
"""

import argparse
import sqlite3
import json
import requests
import subprocess
import time
import shutil
from pathlib import Path
from datetime import datetime
import sys
import os

class AnalyLitAdmin:
    """Classe principale d'administration AnalyLit."""
    
    def __init__(self, projects_dir="projects"):
        self.projects_dir = Path(projects_dir)
        self.database_path = self.projects_dir / "database.db"
        self.api_base_url = "http://localhost:5001/api"
        
        # Assurer que le dossier existe
        self.projects_dir.mkdir(exist_ok=True)
    
    def print_status(self, message, level="INFO"):
        """Affiche un message formaté."""
        colors = {
            "INFO": "\033[0;34m",    # Bleu
            "SUCCESS": "\033[0;32m", # Vert
            "WARNING": "\033[1;33m", # Jaune
            "ERROR": "\033[0;31m",   # Rouge
        }
        reset = "\033[0m"
        timestamp = datetime.now().strftime("%H:%M:%S")
        print(f"{colors.get(level, '')}{timestamp} [{level}] {message}{reset}")
    
    def check_services_status(self):
        """Vérifie l'état des services AnalyLit."""
        self.print_status("Vérification de l'état des services...")
        
        services = [
            ("Backend API", f"{self.api_base_url.replace('/api', '')}/health"),
            ("Frontend", "http://localhost:8080"),
            ("Ollama API", "http://localhost:11434/api/version")
        ]
        
        status_results = {}
        for name, url in services:
            try:
                response = requests.get(url, timeout=5)
                if response.status_code == 200:
                    status_results[name] = "✅ OK"
                    self.print_status(f"{name}: OK", "SUCCESS")
                else:
                    status_results[name] = f"⚠️ HTTP {response.status_code}"
                    self.print_status(f"{name}: HTTP {response.status_code}", "WARNING")
            except requests.RequestException as e:
                status_results[name] = f"❌ Erreur: {str(e)[:50]}"
                self.print_status(f"{name}: Non accessible - {e}", "ERROR")
        
        # Vérification Docker Compose
        try:
            result = subprocess.run(["docker-compose", "ps"], 
                                  capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                container_count = len([line for line in result.stdout.split('\n')[2:] if line.strip()])
                self.print_status(f"Docker Compose: {container_count} container(s) actif(s)", "SUCCESS")
                status_results["Docker Compose"] = f"✅ {container_count} containers"
            else:
                status_results["Docker Compose"] = "❌ Non accessible"
        except (subprocess.TimeoutExpired, FileNotFoundError):
            status_results["Docker Compose"] = "❌ Non installé ou accessible"
            
        return status_results
    
    def database_info(self):
        """Affiche des informations sur la base de données."""
        if not self.database_path.exists():
            self.print_status("Base de données non trouvée!", "ERROR")
            return None
        
        self.print_status("Analyse de la base de données...")
        
        try:
            with sqlite3.connect(self.database_path) as conn:
                cursor = conn.cursor()
                
                # Informations générales
                db_size = self.database_path.stat().st_size / 1024 / 1024  # MB
                self.print_status(f"Taille de la base: {db_size:.2f} MB", "INFO")
                
                # Tables et données
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
                tables = [row[0] for row in cursor.fetchall()]
                
                db_info = {"size_mb": db_size, "tables": {}}
                
                for table in tables:
                    cursor.execute(f"SELECT COUNT(*) FROM {table}")
                    count = cursor.fetchone()[0]
                    db_info["tables"][table] = count
                    self.print_status(f"Table '{table}': {count} enregistrement(s)", "INFO")
                
                # Projets récents
                if "projects" in tables:
                    cursor.execute("SELECT name, status, created_at FROM projects ORDER BY created_at DESC LIMIT 5")
                    recent_projects = cursor.fetchall()
                    
                    if recent_projects:
                        self.print_status("Projets récents:", "INFO")
                        for name, status, created_at in recent_projects:
                            self.print_status(f"  - {name} ({status}) - {created_at}", "INFO")
                
                return db_info
                
        except sqlite3.Error as e:
            self.print_status(f"Erreur base de données: {e}", "ERROR")
            return None
    
    def repair_database(self):
        """Répare la base de données en utilisant le schéma correct."""
        self.print_status("Démarrage de la réparation de la base de données...", "WARNING")
        
        # Backup avant réparation
        if self.database_path.exists():
            backup_path = self.database_path.with_suffix(f".backup.{int(time.time())}")
            shutil.copy2(self.database_path, backup_path)
            self.print_status(f"Backup créé: {backup_path}", "SUCCESS")
        
        try:
            with sqlite3.connect(self.database_path) as conn:
                cursor = conn.cursor()
                
                # Sauvegarder les projets et extractions existants
                self.print_status("Sauvegarde des données existantes...", "INFO")
                try:
                    existing_projects = cursor.execute("SELECT * FROM projects").fetchall()
                except sqlite3.OperationalError:
                    existing_projects = []
                
                # Recréer les tables avec le schéma de server.py
                self.print_status("Recréation des tables avec le schéma correct...", "INFO")
                cursor.execute("DROP TABLE IF EXISTS extractions")
                cursor.execute("DROP TABLE IF EXISTS pipeline_tasks")
                cursor.execute("DROP TABLE IF EXISTS projects")
                cursor.execute("DROP TABLE IF EXISTS users")
                
                # Schéma correct de server.py
                cursor.execute("""
                    CREATE TABLE users (
                        id INTEGER PRIMARY KEY,
                        username TEXT UNIQUE NOT NULL,
                        email TEXT,
                        created_at TEXT DEFAULT (datetime('now')),
                        last_login TEXT
                    )
                """)
                cursor.execute("""
                    CREATE TABLE projects (
                        id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT,
                        owner_id INTEGER NOT NULL, created_at TEXT DEFAULT (datetime('now')),
                        updated_at TEXT DEFAULT (datetime('now')), status TEXT DEFAULT 'pending',
                        model_used TEXT, pmids_count INTEGER DEFAULT 0,
                        extraction_status TEXT DEFAULT 'not_started', results_summary TEXT,
                        FOREIGN KEY(owner_id) REFERENCES users(id)
                    )
                """)
                # Ajoutez ici les autres CREATE TABLE si nécessaire
                
                # Recréer l'utilisateur admin
                cursor.execute("INSERT INTO users (id, username, email) VALUES (?, ?, ?)", (1, "admin", "admin@analylit.local"))
                
                conn.commit()
                self.print_status("Réparation terminée! La base de données est maintenant vide et saine.", "SUCCESS")
                
        except Exception as e:
            self.print_status(f"Erreur lors de la réparation: {e}", "ERROR")
            return False
        
        return True
    
    def cleanup_old_data(self, days=30):
        """Nettoie les données anciennes."""
        self.print_status(f"Nettoyage des données de plus de {days} jours...", "WARNING")
        
        cleanup_stats = {"deleted_projects": 0, "freed_space_mb": 0}
        
        if self.database_path.exists():
            try:
                with sqlite3.connect(self.database_path) as conn:
                    cursor = conn.cursor()
                    
                    # Trouver les projets anciens
                    cutoff_date = datetime.now().timestamp() - (days * 24 * 60 * 60)
                    cursor.execute("""
                        SELECT id, name FROM projects 
                        WHERE datetime(created_at) < datetime(?, 'unixepoch')
                    """, (cutoff_date,))
                    old_projects = cursor.fetchall()
                    
                    for project_id, project_name in old_projects:
                        # Supprimer le dossier du projet
                        project_dir = self.projects_dir / project_id
                        if project_dir.exists():
                            dir_size = sum(f.stat().st_size for f in project_dir.rglob('*') if f.is_file())
                            cleanup_stats["freed_space_mb"] += dir_size / 1024 / 1024
                            shutil.rmtree(project_dir)
                        
                        # Supprimer de la base
                        cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
                        cleanup_stats["deleted_projects"] += 1
                        self.print_status(f"Supprimé: {project_name}", "INFO")
                    
                    conn.commit()
                    
            except Exception as e:
                self.print_status(f"Erreur lors du nettoyage: {e}", "ERROR")
                return cleanup_stats
        
        self.print_status(f"Nettoyage terminé: {cleanup_stats['deleted_projects']} projets supprimés, "
                         f"{cleanup_stats['freed_space_mb']:.2f} MB libérés", "SUCCESS")
        return cleanup_stats
    
    def backup_data(self, backup_dir="backups"):
        """Crée un backup complet des données."""
        backup_path = Path(backup_dir)
        backup_path.mkdir(exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"analylit_backup_{timestamp}"
        backup_full_path = backup_path / backup_name
        
        self.print_status(f"Création du backup: {backup_full_path}", "INFO")
        
        try:
            # Créer le dossier de backup
            backup_full_path.mkdir(exist_ok=True)
            
            # Backup de la base de données
            if self.database_path.exists():
                shutil.copy2(self.database_path, backup_full_path / "database.db")
                db_size = self.database_path.stat().st_size / 1024 / 1024
                self.print_status(f"Base de données sauvegardée ({db_size:.2f} MB)", "SUCCESS")
            
            # Backup des dossiers de projets
            projects_backup = backup_full_path / "projects"
            projects_backup.mkdir(exist_ok=True)
            
            project_count = 0
            total_size = 0
            for project_dir in self.projects_dir.iterdir():
                if project_dir.is_dir() and project_dir.name != "__pycache__":
                    dest_dir = projects_backup / project_dir.name
                    shutil.copytree(project_dir, dest_dir)
                    project_count += 1
                    
                    # Calculer la taille
                    for file in dest_dir.rglob('*'):
                        if file.is_file():
                            total_size += file.stat().st_size
            
            total_size_mb = total_size / 1024 / 1024
            
            # Créer un manifeste
            manifest = {
                "backup_date": datetime.now().isoformat(),
                "analylit_version": "1.0",
                "project_count": project_count,
                "total_size_mb": total_size_mb,
                "database_included": self.database_path.exists()
            }
            
            with open(backup_full_path / "manifest.json", "w") as f:
                json.dump(manifest, f, indent=2)
            
            self.print_status(f"Backup terminé: {project_count} projets, {total_size_mb:.2f} MB", "SUCCESS")
            return backup_full_path
            
        except Exception as e:
            self.print_status(f"Erreur lors du backup: {e}", "ERROR")
            return None
    
    def ollama_status(self):
        """Vérifie l'état d'Ollama et des modèles."""
        self.print_status("Vérification d'Ollama...", "INFO")
        
        try:
            # Statut API
            response = requests.get("http://localhost:11434/api/version", timeout=10)
            if response.status_code == 200:
                self.print_status("Ollama API: OK", "SUCCESS")
                
                # Liste des modèles
                models_response = requests.get("http://localhost:11434/api/tags", timeout=10)
                if models_response.status_code == 200:
                    models_data = models_response.json()
                    models = models_data.get("models", [])
                    
                    if models:
                        self.print_status(f"Modèles disponibles ({len(models)}):", "INFO")
                        for model in models:
                            name = model.get("name", "Inconnu")
                            size = model.get("size", 0)
                            size_gb = size / (1024**3) if size else 0
                            modified = model.get("modified_at", "")
                            self.print_status(f"  - {name} ({size_gb:.1f} GB) - {modified}", "INFO")
                    else:
                        self.print_status("Aucun modèle téléchargé", "WARNING")
                        self.print_status("Téléchargez llama3: docker-compose exec ollama ollama pull llama3", "INFO")
                else:
                    self.print_status("Impossible de récupérer la liste des modèles", "WARNING")
            else:
                self.print_status(f"Ollama API: HTTP {response.status_code}", "ERROR")
                
        except requests.RequestException as e:
            self.print_status(f"Ollama non accessible: {e}", "ERROR")
            self.print_status("Vérifiez que le container Ollama est démarré", "INFO")
    
    def system_info(self):
        """Affiche les informations système."""
        self.print_status("Informations système AnalyLit:", "INFO")
        
        # Version AnalyLit
        self.print_status("Version: 1.0", "INFO")
        
        # Espace disque
        try:
            total, used, free = shutil.disk_usage(".")
            self.print_status(f"Espace disque: {free // (2**30):.1f} GB libres / {total // (2**30):.1f} GB total", "INFO")
        except:
            pass
        
        # Docker
        try:
            result = subprocess.run(["docker", "--version"], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                docker_version = result.stdout.strip()
                self.print_status(f"Docker: {docker_version}", "INFO")
        except:
            self.print_status("Docker: Non accessible", "WARNING")
        
        # Docker Compose
        try:
            result = subprocess.run(["docker-compose", "--version"], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                compose_version = result.stdout.strip()
                self.print_status(f"Docker Compose: {compose_version}", "INFO")
        except:
            self.print_status("Docker Compose: Non accessible", "WARNING")


def main():
    """Point d'entrée principal."""
    parser = argparse.ArgumentParser(description="Utilitaire d'administration AnalyLit v1.0")
    parser.add_argument("--projects-dir", default="projects", help="Dossier des projets")
    
    subparsers = parser.add_subparsers(dest="command", help="Commandes disponibles")
    
    # Commande status
    status_parser = subparsers.add_parser("status", help="Vérifier l'état des services")
    
    # Commande database
    db_parser = subparsers.add_parser("database", help="Gestion de la base de données")
    db_subparsers = db_parser.add_subparsers(dest="db_action")
    db_subparsers.add_parser("info", help="Informations sur la base")
    db_subparsers.add_parser("repair", help="Réparer la base de données")
    
    # Commande cleanup
    cleanup_parser = subparsers.add_parser("cleanup", help="Nettoyer les données anciennes")
    cleanup_parser.add_argument("--days", type=int, default=30, help="Données plus anciennes que X jours")
    
    # Commande backup
    backup_parser = subparsers.add_parser("backup", help="Créer un backup")
    backup_parser.add_argument("--dir", default="backups", help="Dossier de backup")
    
    # Commande ollama
    ollama_parser = subparsers.add_parser("ollama", help="État d'Ollama")
    
    # Commande info
    info_parser = subparsers.add_parser("info", help="Informations système")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Initialiser l'admin
    admin = AnalyLitAdmin(args.projects_dir)
    
    # Banner
    print("\n" + "="*50)
    print("🔧 AnalyLit Administration Tool v1.0")
    print("="*50)
    
    # Exécuter la commande
    if args.command == "status":
        admin.check_services_status()
    
    elif args.command == "database":
        if args.db_action == "info":
            admin.database_info()
        elif args.db_action == "repair":
            admin.repair_database()
        else:
            db_parser.print_help()
    
    elif args.command == "cleanup":
        admin.cleanup_old_data(args.days)
    
    elif args.command == "backup":
        admin.backup_data(args.dir)
    
    elif args.command == "ollama":
        admin.ollama_status()
    
    elif args.command == "info":
        admin.system_info()
    
    print("="*50)


if __name__ == "__main__":
    main()
