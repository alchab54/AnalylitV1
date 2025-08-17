#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🚀 LANCEUR PRINCIPAL - Système d'extraction et optimisation Ollama/PRISMA
Orchestre l'ensemble du pipeline d'analyse, du lancement de l'extraction
à l'optimisation finale des données.
Peut être utilisé en mode interactif ou commandé par le serveur.
"""

import os
import sys
import asyncio
import subprocess
from pathlib import Path
import requests
import logging
import argparse

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class MainLauncher:
    """Lanceur principal intelligent avec diagnostics et orchestration."""

    def __init__(self):
        self.current_dir = Path('.')
        self.required_files = [
            'pmid_list.txt',
            'async_extractor_ollama_only.py',
            'ollama_optimization_pipeline_fixed.py',
            'artifact_validator.py',
            'statistical_enhancer.py',
            'demographic_expander.py',
            'prisma_mapper.py'
        ]

    def check_prerequisites(self) -> bool:
        """Vérifie tous les prérequis du système."""
        print("\n🔍 VÉRIFICATION DES PRÉREQUIS SYSTÈME")
        print("="*60)
        checks = []

        # 1. Fichiers requis
        for file in self.required_files:
            if Path(file).exists():
                print(f"✅ {file}")
                checks.append(True)
            else:
                print(f"❌ {file} - MANQUANT")
                checks.append(False)

        # 2. Connexion Ollama
        try:
            response = requests.get("http://localhost:11434/api/tags", timeout=5)
            if response.status_code == 200:
                print(f"✅ Ollama connecté")
                checks.append(True)
            else:
                print(f"❌ Ollama réponse HTTP {response.status_code}")
                checks.append(False)
        except requests.RequestException:
            print("❌ Ollama non accessible.")
            checks.append(False)
        
        success_rate = sum(checks) / len(checks) if checks else 0
        print(f"\n📊 Prérequis: {sum(checks)}/{len(checks)} ({success_rate*100:.0f}%)")
        return success_rate >= 0.9

    async def run_extraction(self, pmid_file: Path, model: str, output_file: Path):
        """Lance le script d'extraction des données."""
        print("\n🚀 LANCEMENT DE L'EXTRACTION")
        cmd = [
            sys.executable, 'async_extractor_ollama_only.py',
            '--pmids-file', str(pmid_file),
            '--model', model,
            '--output', str(output_file)
        ]
        process = await asyncio.create_subprocess_exec(*cmd, stdout=sys.stdout, stderr=sys.stderr)
        returncode = await process.wait()
        if returncode != 0:
            raise subprocess.CalledProcessError(returncode, cmd)
        print("✅ Extraction terminée avec succès!")

    async def run_optimization(self, input_file: Path, output_file: Path):
        """Lance le pipeline d'optimisation."""
        print("\n📊 LANCEMENT DE L'OPTIMISATION")
        cmd = [
            sys.executable, 'ollama_optimization_pipeline_fixed.py',
            '--input', str(input_file),
            '--output', str(output_file)
        ]
        process = await asyncio.create_subprocess_exec(*cmd, stdout=sys.stdout, stderr=sys.stderr)
        returncode = await process.wait()
        if returncode != 0:
            raise subprocess.CalledProcessError(returncode, cmd)
        print("✅ Optimisation terminée avec succès!")

    async def run_full_pipeline(self, pmid_file: Path, model: str, output_file: Path):
        """Exécute l'extraction puis l'optimisation en séquence."""
        temp_extraction_file = output_file.with_suffix('.temp_extraction.csv')
        
        await self.run_extraction(pmid_file, model, temp_extraction_file)
        await self.run_optimization(temp_extraction_file, output_file)
        
        # Nettoyage du fichier temporaire
        temp_extraction_file.unlink(missing_ok=True)
        print("\n🎉 Pipeline complet terminé avec succès!")

    async def interactive_menu(self):
        """Menu interactif pour guider l'utilisateur."""
        if not self.check_prerequisites():
            print("\n⚠️ Certains prérequis sont manquants. Veuillez les installer avant de continuer.")
            return

        while True:
            print("\n" + "="*60)
            print("🤖 MENU PRINCIPAL ANALYLIT")
            print("="*60)
            print("1. Lancer le pipeline complet (Extraction + Optimisation)")
            print("2. Lancer l'extraction seulement")
            print("3. Lancer l'optimisation seulement (sur un fichier existant)")
            print("4. Vérifier les prérequis")
            print("0. Quitter")
            
            choice = input("\n➤ Votre choix: ").strip()

            if choice == '1':
                pmid_file = Path("pmid_list.txt")
                output_file = Path("results/final_optimized_results.csv")
                output_file.parent.mkdir(exist_ok=True)
                await self.run_full_pipeline(pmid_file, "llama3", output_file)
            elif choice == '2':
                pmid_file = Path("pmid_list.txt")
                output_str = input("Nom du fichier de sortie pour l'extraction (ex: results/extraction.csv): ").strip()
                output_file = Path(output_str)
                output_file.parent.mkdir(exist_ok=True, parents=True)
                await self.run_extraction(pmid_file, "llama3", output_file)
            elif choice == '3':
                input_str = input("Nom du fichier d'entrée (résultat d'une extraction): ").strip()
                input_file = Path(input_str)
                if not input_file.exists():
                    print(f"❌ Fichier d'entrée non trouvé : {input_file}")
                    continue
                
                output_str = input("Nom du fichier de sortie final (ex: results/optimized.csv): ").strip()
                output_file = Path(output_str)
                output_file.parent.mkdir(exist_ok=True, parents=True)
                await self.run_optimization(input_file, output_file)
            elif choice == '4':
                self.check_prerequisites()
            elif choice == '0':
                print("👋 Au revoir!")
                break
            else:
                print("❌ Choix invalide.")
            input("\nAppuyez sur Entrée pour continuer...")


async def main():
    """Point d'entrée principal pour le lanceur."""
    parser = argparse.ArgumentParser(description="Lanceur du pipeline AnalyLit.")
    parser.add_argument("action", nargs='?', default='interactive', help="Action à effectuer (ex: 'run_full_pipeline', 'interactive').")
    parser.add_argument("--model", default="llama3", help="Modèle Ollama à utiliser.")
    parser.add_argument("--pmids-file", type=Path, help="Chemin vers le fichier contenant les PMIDs.")
    parser.add_argument("--output-file", type=Path, help="Chemin vers le fichier de sortie CSV.")
    parser.add_argument("--input-file", type=Path, help="Chemin vers le fichier d'entrée pour l'optimisation.")
    args = parser.parse_args()

    launcher = MainLauncher()

    if args.action == 'interactive':
        await launcher.interactive_menu()
    elif args.action == 'run_full_pipeline':
        if not all([args.pmids_file, args.output_file]):
            print("❌ Erreur: --pmids-file et --output-file sont requis pour cette action.")
            sys.exit(1)
        await launcher.run_full_pipeline(args.pmids_file, args.model, args.output_file)
    else:
        print(f"❌ Action inconnue: {args.action}")
        sys.exit(1)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n👋 Arrêt du programme.")
    except Exception as e:
        print(f"\n❌ Une erreur fatale est survenue: {e}")
        sys.exit(1)
