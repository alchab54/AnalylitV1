#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
AnalyLit - Tests d'Intégration et de Validation
Version 1.0 - Suite de tests complète
"""

import unittest
import requests
import time
import json
import sqlite3
from pathlib import Path
import subprocess
import tempfile
import pandas as pd
from unittest.mock import patch, MagicMock
import asyncio
import sys
import os

# Configuration des tests
API_BASE_URL = "http://localhost:5001/api"
FRONTEND_URL = "http://localhost:8080"
OLLAMA_URL = "http://localhost:11434"
DATABASE_PATH = Path("projects/database.db")

class TestAnalyLitDeployment(unittest.TestCase):
    """Tests de déploiement et configuration système."""
    
    @classmethod
    def setUpClass(cls):
        """Vérification que les services sont déployés."""
        print("\n🔧 Vérification du déploiement AnalyLit...")
        
        # Vérifier que Docker Compose est lancé
        result = subprocess.run(["docker-compose", "ps"], 
                              capture_output=True, text=True)
        if result.returncode != 0:
            raise unittest.SkipTest("Docker Compose n'est pas lancé")
        
        # Attendre que les services soient prêts
        cls._wait_for_services()
    
    @classmethod
    def _wait_for_services(cls, timeout=60):
        """Attendre que tous les services soient opérationnels."""
        services = [
            ("Backend Flask", f"{API_BASE_URL.replace('/api', '')}/health"),
            ("Frontend NGINX", FRONTEND_URL),
            ("Ollama API", f"{OLLAMA_URL}/api/version")
        ]
        
        for name, url in services:
            print(f"   Attente de {name}...")
            start_time = time.time()
            while time.time() - start_time < timeout:
                try:
                    response = requests.get(url, timeout=5)
                    if response.status_code == 200:
                        print(f"   ✅ {name} opérationnel")
                        break
                except requests.RequestException:
                    pass
                time.sleep(2)
            else:
                raise unittest.SkipTest(f"Service {name} non disponible après {timeout}s")
    
    def test_docker_services_running(self):
        """Vérifier que tous les containers Docker sont actifs."""
        result = subprocess.run(["docker-compose", "ps", "-q"], 
                              capture_output=True, text=True)
        container_ids = result.stdout.strip().split('\n')
        active_containers = [cid for cid in container_ids if cid]
        
        # Vérifier qu'au moins 3 containers sont actifs (backend, frontend, ollama)
        self.assertGreaterEqual(len(active_containers), 3, 
                              "Pas assez de containers actifs")
    
    def test_ports_accessible(self):
        """Vérifier l'accessibilité des ports essentiels."""
        ports_to_test = [
            (8080, "Frontend NGINX"),
            (5001, "Backend Flask"), 
            (11434, "Ollama API")
        ]
        
        for port, service_name in ports_to_test:
            with self.subTest(port=port, service=service_name):
                try:
                    response = requests.get(f"http://localhost:{port}", timeout=5)
                    # 200 ou 404 acceptable (service répond)
                    self.assertIn(response.status_code, [200, 404], 
                                f"Port {port} ({service_name}) non accessible")
                except requests.RequestException as e:
                    self.fail(f"Port {port} ({service_name}) non accessible: {e}")


class TestBackendAPI(unittest.TestCase):
    """Tests de l'API Backend Flask."""
    
    def test_health_endpoint(self):
        """Test de l'endpoint de santé."""
        response = requests.get(f"{API_BASE_URL.replace('/api', '')}/health")
        self.assertEqual(response.status_code, 200)
        
        data = response.json()
        self.assertEqual(data['status'], 'healthy')
        self.assertIn('timestamp', data)
        self.assertIn('database', data)
        self.assertIn('websocket', data)
    
    def test_projects_crud(self):
        """Test des opérations CRUD sur les projets."""
        # GET - Liste des projets (initialement vide ou avec des projets existants)
        response = requests.get(f"{API_BASE_URL}/projects")
        self.assertEqual(response.status_code, 200)
        initial_projects = response.json()
        self.assertIsInstance(initial_projects, list)
        
        # POST - Créer un nouveau projet
        new_project = {"name": "Test Project Integration"}
        response = requests.post(f"{API_BASE_URL}/projects", json=new_project)
        self.assertEqual(response.status_code, 201)
        
        created_project = response.json()
        self.assertIn('id', created_project)
        self.assertEqual(created_project['name'], "Test Project Integration")
        project_id = created_project['id']
        
        # GET - Récupérer le projet créé
        response = requests.get(f"{API_BASE_URL}/projects/{project_id}")
        self.assertEqual(response.status_code, 200)
        
        project_details = response.json()
        self.assertEqual(project_details['name'], "Test Project Integration")
        
        # Cleanup - Supprimer le projet de test (si endpoint DELETE existe)
        # Sinon, nettoyage en base directe
        self._cleanup_test_project(project_id)
    
    def _cleanup_test_project(self, project_id):
        """Nettoie un projet de test."""
        try:
            if DATABASE_PATH.exists():
                with sqlite3.connect(DATABASE_PATH) as conn:
                    cursor = conn.cursor()
                    cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
                    conn.commit()
        except Exception as e:
            print(f"Avertissement: Nettoyage échoué pour {project_id}: {e}")
    
    def test_ollama_models_endpoint(self):
        """Test de récupération des modèles Ollama."""
        response = requests.get(f"{API_BASE_URL}/ollama/models")
        self.assertEqual(response.status_code, 200)
        
        data = response.json()
        self.assertIn('models', data)
        self.assertIn('recommended', data)
        self.assertIn('available', data)
        
        if data['available']:
            self.assertIsInstance(data['models'], list)
            self.assertTrue(len(data['models']) > 0, "Aucun modèle Ollama disponible")


class TestFrontendInterface(unittest.TestCase):
    """Tests de l'interface utilisateur."""
    
    def test_main_page_loads(self):
        """Test que la page principale se charge."""
        response = requests.get(FRONTEND_URL)
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/html', response.headers.get('content-type', ''))
        
        # Vérifier la présence d'éléments clés
        content = response.text
        self.assertIn('AnalyLit', content)
        self.assertIn('app.js', content)
        self.assertIn('style.css', content)
    
    def test_static_assets(self):
        """Test que les ressources statiques se chargent."""
        assets = [
            ('app.js', 'application/javascript'),
            ('style.css', 'text/css')
        ]
        
        for asset, expected_type in assets:
            with self.subTest(asset=asset):
                response = requests.get(f"{FRONTEND_URL}/{asset}")
                self.assertEqual(response.status_code, 200)
                content_type = response.headers.get('content-type', '')
                self.assertIn(expected_type, content_type)


class TestDatabaseIntegrity(unittest.TestCase):
    """Tests d'intégrité de la base de données."""
    
    def test_database_exists(self):
        """Vérifier que la base de données existe."""
        self.assertTrue(DATABASE_PATH.exists(), 
                       "Base de données SQLite non trouvée")
    
    def test_database_schema(self):
        """Vérifier le schéma de la base de données."""
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            
            # Vérifier les tables essentielles
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]
            
            required_tables = ['users', 'projects']
            for table in required_tables:
                self.assertIn(table, tables, f"Table {table} manquante")
            
            # Vérifier la structure de la table projects
            cursor.execute("PRAGMA table_info(projects)")
            columns = [row[1] for row in cursor.fetchall()]
            
            required_columns = ['id', 'name', 'owner_id', 'created_at', 'updated_at', 'status']
            for column in required_columns:
                self.assertIn(column, columns, f"Colonne {column} manquante dans projects")
    
    def test_database_operations(self):
        """Test des opérations de base sur la database."""
        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()
            
            # Test insertion
            test_id = f"test-{int(time.time())}"
            cursor.execute("""
                INSERT INTO projects (id, name, owner_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
            """, (test_id, "Test DB Operation", 1, 
                  "2024-01-01T00:00:00", "2024-01-01T00:00:00"))
            
            # Test récupération
            cursor.execute("SELECT name FROM projects WHERE id = ?", (test_id,))
            result = cursor.fetchone()
            self.assertIsNotNone(result)
            self.assertEqual(result[0], "Test DB Operation")
            
            # Test suppression (nettoyage)
            cursor.execute("DELETE FROM projects WHERE id = ?", (test_id,))
            
            conn.commit()


class TestOllamaIntegration(unittest.TestCase):
    """Tests d'intégration avec Ollama."""
    
    def test_ollama_api_accessible(self):
        """Vérifier que l'API Ollama est accessible."""
        try:
            response = requests.get(f"{OLLAMA_URL}/api/version", timeout=10)
            self.assertEqual(response.status_code, 200)
        except requests.RequestException as e:
            self.skipTest(f"Ollama API non accessible: {e}")
    
    def test_ollama_models_list(self):
        """Test de listage des modèles Ollama."""
        try:
            response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=10)
            if response.status_code == 200:
                data = response.json()
                self.assertIn('models', data)
                
                if len(data['models']) > 0:
                    # Au moins un modèle disponible
                    self.assertIsInstance(data['models'][0], dict)
                    self.assertIn('name', data['models'][0])
                else:
                    print("⚠️  Aucun modèle Ollama téléchargé")
        except requests.RequestException:
            self.skipTest("Ollama API non disponible pour test des modèles")


class TestPipelineComponents(unittest.TestCase):
    """Tests des composants du pipeline d'analyse."""
    
    def test_async_extractor_import(self):
        """Test d'import du module extracteur principal."""
        try:
            from async_extractor_ollama_only import AdvancedOllamaOnlyConfig, AsyncExtractionOrchestrator
            
            # Test de configuration
            config = AdvancedOllamaOnlyConfig(
                max_concurrent_requests=2,
                ollama_model="llama3"
            )
            self.assertEqual(config.max_concurrent_requests, 2)
            self.assertEqual(config.ollama_model, "llama3")
            
        except ImportError as e:
            self.skipTest(f"Module extracteur non importable: {e}")
    
    def test_prisma_mapper_import(self):
        """Test d'import du mapper PRISMA."""
        try:
            from prisma_mapper import PRISMAMapper, PRISMARecord
            
            mapper = PRISMAMapper()
            self.assertIsInstance(mapper.stats, dict)
            
            # Test de mapping basique
            test_data = {
                'study_identification': {'study_type': 'RCT', 'study_design': 'Randomized'},
                'conclusions': {'main_conclusions': 'Test conclusion'}
            }
            
            result = mapper.map_to_prisma(test_data)
            self.assertIsInstance(result, dict)
            
        except ImportError as e:
            self.skipTest(f"Module PRISMA mapper non importable: {e}")
    
    def test_utils_shared_import(self):
        """Test d'import des utilitaires partagés."""
        try:
            from utils_shared import TextProcessor, JSONParser, ValidationUtils
            
            # Test TextProcessor
            cleaned = TextProcessor.clean_text("  Texte   avec espaces  ")
            self.assertEqual(cleaned, "Texte avec espaces")
            
            # Test JSONParser
            json_str = '{"test": "value"}'
            parsed = JSONParser.parse_llm_response(json_str)
            self.assertEqual(parsed["test"], "value")
            
        except ImportError as e:
            self.skipTest(f"Module utils_shared non importable: {e}")


class TestEndToEndWorkflow(unittest.TestCase):
    """Tests de bout en bout du workflow complet."""
    
    def test_project_creation_workflow(self):
        """Test du workflow complet de création de projet."""
        project_name = f"E2E Test Project {int(time.time())}"
        
        # 1. Créer projet
        response = requests.post(f"{API_BASE_URL}/projects", 
                               json={"name": project_name})
        self.assertEqual(response.status_code, 201)
        
        project = response.json()
        project_id = project['id']
        
        try:
            # 2. Récupérer détails projet
            response = requests.get(f"{API_BASE_URL}/projects/{project_id}")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['name'], project_name)
            
            # 3. Test endpoints de synthèse (sans données réelles)
            response = requests.post(f"{API_BASE_URL}/projects/{project_id}/discussion-draft")
            self.assertEqual(response.status_code, 200)
            self.assertIn('draft', response.json())
            
            response = requests.get(f"{API_BASE_URL}/projects/{project_id}/knowledge-graph")
            self.assertEqual(response.status_code, 200)
            self.assertIn('graph', response.json())
            
        finally:
            # Nettoyage
            self._cleanup_test_project(project_id)
    
    def _cleanup_test_project(self, project_id):
        """Nettoie un projet de test."""
        try:
            if DATABASE_PATH.exists():
                with sqlite3.connect(DATABASE_PATH) as conn:
                    cursor = conn.cursor()
                    cursor.execute("DELETE FROM projects WHERE id = ?", (project_id,))
                    conn.commit()
        except Exception:
            pass


def run_performance_benchmark():
    """Lance un benchmark de performance basique."""
    print("\n🏃‍♂️ Benchmark de Performance AnalyLit")
    print("=" * 50)
    
    # Test de performance API
    start_time = time.time()
    total_requests = 10
    successful_requests = 0
    
    for i in range(total_requests):
        try:
            response = requests.get(f"{API_BASE_URL}/projects", timeout=5)
            if response.status_code == 200:
                successful_requests += 1
        except:
            pass
    
    duration = time.time() - start_time
    
    print(f"Requêtes API: {successful_requests}/{total_requests} en {duration:.2f}s")
    print(f"Débit API: {successful_requests/duration:.2f} req/s")
    
    # Test de performance Frontend
    try:
        start_time = time.time()
        response = requests.get(FRONTEND_URL)
        frontend_load_time = time.time() - start_time
        
        if response.status_code == 200:
            content_size = len(response.content)
            print(f"Chargement Frontend: {frontend_load_time:.2f}s ({content_size} bytes)")
        else:
            print("⚠️ Frontend non accessible pour benchmark")
    except:
        print("⚠️ Erreur benchmark Frontend")


if __name__ == '__main__':
    print("🧪 Suite de Tests AnalyLit v1.0")
    print("=" * 40)
    
    # Configuration des tests
    unittest.TestLoader.sortTestMethodsUsing = None
    
    # Créer la suite de tests
    test_classes = [
        TestAnalyLitDeployment,
        TestBackendAPI, 
        TestFrontendInterface,
        TestDatabaseIntegrity,
        TestOllamaIntegration,
        TestPipelineComponents,
        TestEndToEndWorkflow
    ]
    
    suite = unittest.TestSuite()
    for test_class in test_classes:
        tests = unittest.TestLoader().loadTestsFromTestCase(test_class)
        suite.addTests(tests)
    
    # Exécuter les tests
    runner = unittest.TextTestRunner(verbosity=2, buffer=True)
    result = runner.run(suite)
    
    # Benchmark de performance
    if result.wasSuccessful():
        run_performance_benchmark()
    
    # Résumé final
    print("\n" + "=" * 50)
    if result.wasSuccessful():
        print("✅ Tous les tests sont passés! AnalyLit est opérationnel.")
    else:
        print(f"❌ {len(result.failures + result.errors)} test(s) échoué(s)")
        for test, traceback in result.failures + result.errors:
            print(f"   - {test}")
    
    print(f"Tests exécutés: {result.testsRun}")
    print(f"Échecs: {len(result.failures)}")
    print(f"Erreurs: {len(result.errors)}")
    
    sys.exit(0 if result.wasSuccessful() else 1)