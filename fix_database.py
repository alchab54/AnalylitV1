#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3
import os
import datetime
from pathlib import Path

def fix_database():
    """Corrige la base de données en recréant les tables avec le schéma correct."""
    
    projects_dir = Path("projects")
    projects_dir.mkdir(exist_ok=True)
    database_file = projects_dir / "database.db"
    
    print(f"🔧 Correction de la base de données: {database_file}")
    
    try:
        with sqlite3.connect(database_file) as conn:
            cursor = conn.cursor()
            
            # Sauvegarder les projets existants
            print("💾 Sauvegarde des projets existants...")
            try:
                existing_projects = cursor.execute("SELECT * FROM projects").fetchall()
                print(f"   Trouvé {len(existing_projects)} projet(s) existant(s)")
            except sqlite3.OperationalError:
                existing_projects = []
                print("   Aucun projet existant trouvé")
            
            # Supprimer les tables existantes
            print("🗑️ Suppression des tables existantes...")
            cursor.execute("DROP TABLE IF EXISTS projects")
            cursor.execute("DROP TABLE IF EXISTS users")
            cursor.execute("DROP TABLE IF EXISTS extractions")
            cursor.execute("DROP TABLE IF EXISTS pipeline_tasks")
            
            # Recréer les tables avec le schéma correct de server.py
            print("🏗️ Création des nouvelles tables...")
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
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT,
                    owner_id INTEGER NOT NULL,
                    created_at TEXT DEFAULT (datetime('now')),
                    updated_at TEXT DEFAULT (datetime('now')),
                    status TEXT DEFAULT 'pending',
                    model_used TEXT,
                    pmids_count INTEGER DEFAULT 0,
                    extraction_status TEXT DEFAULT 'not_started',
                    results_summary TEXT,
                    FOREIGN KEY(owner_id) REFERENCES users(id)
                )
            """)
            
            # Insérer l'utilisateur admin
            cursor.execute("INSERT INTO users (id, username, email) VALUES (?, ?, ?)", (1, "admin", "admin@analylit.local"))
            
            # Restaurer les projets existants
            if existing_projects:
                print("Restoring projects...")
                for project in existing_projects:
                    try:
                        # Adapter à la nouvelle structure de la table 'projects'
                        cursor.execute(
                            "INSERT INTO projects (id, name, description, owner_id, created_at, updated_at, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (project[0], project[1], project[2], project[3], project[4], project[5], project[6])
                        )
                    except IndexError:
                         cursor.execute(
                            "INSERT INTO projects (id, name, owner_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                            (project[0], project[1], 1, datetime.datetime.now().isoformat(), datetime.datetime.now().isoformat())
                        )
            
            conn.commit()
            print("✅ Base de données corrigée avec succès!")
            
    except Exception as e:
        print(f"❌ Erreur lors de la correction: {e}")
        raise

if __name__ == "__main__":
    fix_database()
