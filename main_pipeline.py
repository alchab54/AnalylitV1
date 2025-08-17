#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Pipeline Principal AnalyLit - Orchestrateur Complet
Intègre tous les modules d'analyse pour un pipeline end-to-end
"""

import asyncio
import sys
from pathlib import Path
import pandas as pd
import logging
from datetime import datetime
from typing import List, Optional

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('analylit_pipeline.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

class AnalyLitPipeline:
    """Pipeline complet d'analyse de littérature scientifique."""
    
    def __init__(self, 
                 output_dir: str = "pipeline_output",
                 model: str = "llama3",
                 max_concurrent: int = 6):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.model = model
        self.max_concurrent = max_concurrent
        
        # Fichiers de sortie
        self.extraction_file = self.output_dir / "1_extracted_data.csv"
        self.enhanced_stats_file = self.output_dir / "2_enhanced_statistics.csv"
        self.expanded_demo_file = self.output_dir / "3_expanded_demographics.csv"
        self.validated_file = self.output_dir / "4_validated_artifacts.csv"
        self.final_results_file = self.output_dir / "5_final_results.csv"
        self.prisma_dir = self.output_dir / "prisma_output"
        
        logger.info(f"Pipeline initialisé - Sortie: {self.output_dir}")
    
    def load_pmids_from_sources(self, sources: List[str]) -> List[str]:
        """Charge les PMIDs depuis diverses sources."""
        pmids = []
        
        for source in sources:
            source_path = Path(source)
            
            if not source_path.exists():
                logger.warning(f"Source non trouvée: {source}")
                continue
            
            try:
                if source_path.suffix.lower() == '.txt':
                    pmids.extend(self._load_pmids_txt(source_path))
                elif source_path.suffix.lower() == '.csv':
                    pmids.extend(self._load_pmids_csv(source_path))
                elif source_path.suffix.lower() == '.ris':
                    pmids.extend(self._load_pmids_ris(source_path))
                else:
                    logger.warning(f"Format non supporté: {source_path.suffix}")
                    
            except Exception as e:
                logger.error(f"Erreur chargement {source}: {e}")
        
        # Supprimer doublons et trier
        unique_pmids = list(set(pmids))
        unique_pmids.sort()
        
        logger.info(f"PMIDs chargés: {len(unique_pmids)} uniques sur {len(pmids)} total")
        return unique_pmids
    
    def _load_pmids_txt(self, file_path: Path) -> List[str]:
        """Charge PMIDs depuis un fichier texte."""
        pmids = []
        with open(file_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and line.isdigit():
                    pmids.append(line)
        return pmids
    
    def _load_pmids_csv(self, file_path: Path) -> List[str]:
        """Charge PMIDs depuis un fichier CSV."""
        pmids = []
        try:
            df = pd.read_csv(file_path)
            
            # Chercher colonne PMID
            pmid_columns = ['PMID', 'pmid', 'PubMed ID', 'pubmed_id', 'id']
            pmid_col = None
            
            for col in pmid_columns:
                if col in df.columns:
                    pmid_col = col
                    break
            
            if pmid_col:
                pmids = df[pmid_col].dropna().astype(str).tolist()
                pmids = [pmid for pmid in pmids if pmid.isdigit()]
            
        except Exception as e:
            logger.error(f"Erreur lecture CSV: {e}")
        
        return pmids
    
    def _load_pmids_ris(self, file_path: Path) -> List[str]:
        """Charge PMIDs depuis un fichier RIS."""
        pmids = []
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                
            import re
            pmid_patterns = [
                r'AN\s*-\s*(\d{7,9})',
                r'M3\s*-\s*(\d{7,9})',
                r'PMID-\s*(\d{7,9})'
            ]
            
            for pattern in pmid_patterns:
                matches = re.findall(pattern, content)
                pmids.extend(matches)
                
        except Exception as e:
            logger.error(f"Erreur lecture RIS: {e}")
        
        return pmids
    
    async def run_extraction(self, pmids: List[str]) -> bool:
        """Étape 1: Extraction des abstracts et analyse IA."""
        logger.info(f"🔄 Étape 1/5: Extraction pour {len(pmids)} PMIDs")
        
        try:
            from async_extractor_ollama_only import AsyncExtractionOrchestrator, AdvancedOllamaOnlyConfig
            
            config = AdvancedOllamaOnlyConfig(
                ollama_model=self.model,
                max_concurrent_requests=self.max_concurrent,
                max_requests_per_minute=25,
                enable_prisma_mapping=True
            )
            
            orchestrator = AsyncExtractionOrchestrator(config)
            await orchestrator.run(pmids, self.extraction_file)
            
            if self.extraction_file.exists():
                df = pd.read_csv(self.extraction_file)
                logger.info(f"✅ Extraction terminée: {len(df)} enregistrements")
                return True
            else:
                logger.error("❌ Fichier d'extraction non créé")
                return False
                
        except Exception as e:
            logger.error(f"❌ Erreur extraction: {e}")
            return False
    
    def run_statistical_enhancement(self) -> bool:
        """Étape 2: Enrichissement statistique."""
        logger.info("🔄 Étape 2/5: Enrichissement statistique PRISMA")
        
        try:
            from statistical_enhancer import enhance_with_advanced_statistics_prisma
            
            enhance_with_advanced_statistics_prisma(
                str(self.extraction_file),
                str(self.enhanced_stats_file)
            )
            
            if self.enhanced_stats_file.exists():
                df = pd.read_csv(self.enhanced_stats_file)
                logger.info(f"✅ Enrichissement statistique terminé: {len(df)} enregistrements")
                return True
            else:
                logger.error("❌ Fichier d'enrichissement statistique non créé")
                return False
                
        except Exception as e:
            logger.error(f"❌ Erreur enrichissement statistique: {e}")
            return False
    
    def run_demographic_expansion(self) -> bool:
        """Étape 3: Expansion démographique."""
        logger.info("🔄 Étape 3/5: Expansion démographique")
        
        try:
            from demographic_expander import expand_advanced_demographics
            
            expand_advanced_demographics(
                str(self.enhanced_stats_file),
                str(self.expanded_demo_file)
            )
            
            if self.expanded_demo_file.exists():
                df = pd.read_csv(self.expanded_demo_file)
                logger.info(f"✅ Expansion démographique terminée: {len(df)} enregistrements")
                return True
            else:
                logger.error("❌ Fichier d'expansion démographique non créé")
                return False
                
        except Exception as e:
            logger.error(f"❌ Erreur expansion démographique: {e}")
            return False
    
    def run_artifact_validation(self) -> bool:
        """Étape 4: Validation des artefacts."""
        logger.info("🔄 Étape 4/5: Validation avancée des artefacts")
        
        try:
            from artifact_validator import enhanced_post_process
            
            enhanced_post_process(
                str(self.expanded_demo_file),
                str(self.validated_file)
            )
            
            if self.validated_file.exists():
                df = pd.read_csv(self.validated_file)
                logger.info(f"✅ Validation des artefacts terminée: {len(df)} enregistrements")
                return True
            else:
                logger.error("❌ Fichier de validation non créé")
                return False
                
        except Exception as e:
            logger.error(f"❌ Erreur validation des artefacts: {e}")
            return False
    
    def run_prisma_generation(self) -> bool:
        """Étape 5: Génération PRISMA et rapports finaux."""
        logger.info("🔄 Étape 5/5: Génération PRISMA et rapports")
        
        try:
            from extract_prisma_flow import AdvancedPRISMAFlowExtractor
            
            # Créer le dossier PRISMA
            self.prisma_dir.mkdir(exist_ok=True)
            
            extractor = AdvancedPRISMAFlowExtractor(
                input_file=str(self.validated_file)
            )
            
            extractor.run_complete_prisma_extraction()
            
            # Copier le fichier final
            if self.validated_file.exists():
                import shutil
                shutil.copy2(self.validated_file, self.final_results_file)
                
                df = pd.read_csv(self.final_results_file)
                logger.info(f"✅ Pipeline PRISMA terminé: {len(df)} enregistrements finaux")
                return True
            else:
                logger.error("❌ Fichier validé non trouvé pour PRISMA")
                return False
                
        except Exception as e:
            logger.error(f"❌ Erreur génération PRISMA: {e}")
            # Copier quand même le fichier final même si PRISMA échoue
            if self.validated_file.exists():
                import shutil
                shutil.copy2(self.validated_file, self.final_results_file)
                return True
            return False
    
    def generate_final_report(self) -> str:
        """Génère un rapport final de synthèse."""
        logger.info("📊 Génération du rapport final...")
        
        try:
            if not self.final_results_file.exists():
                return "❌ Fichier de résultats finaux non trouvé"
            
            df = pd.read_csv(self.final_results_file)
            
            # Statistiques de base
            total_studies = len(df)
            avg_validation_score = df.get('validation_score', pd.Series([0])).mean()
            high_quality_studies = len(df[df.get('validation_score', 0) > 0.7]) if 'validation_score' in df.columns else 0
            
            # Répartition par statut
            status_counts = df.get('extraction_status', pd.Series()).value_counts()
            
            report = f"""
=== RAPPORT FINAL ANALYLIT ===
Généré le: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

📊 STATISTIQUES GLOBALES:
- Total des études analysées: {total_studies}
- Score de validation moyen: {avg_validation_score:.2f}
- Études haute qualité (score > 0.7): {high_quality_studies}

📈 RÉPARTITION PAR STATUT:
"""
            
            for status, count in status_counts.items():
                report += f"- {status}: {count}\n"
            
            report += f"""
📁 FICHIERS GÉNÉRÉS:
- Extraction initiale: {self.extraction_file.name}
- Statistiques enrichies: {self.enhanced_stats_file.name}
- Démographie étendue: {self.expanded_demo_file.name}
- Artefacts validés: {self.validated_file.name}
- Résultats finaux: {self.final_results_file.name}

🎯 PRÊT POUR:
- Analyse approfondie par IA
- Génération de discussions
- Export vers outils de méta-analyse
- Publication selon standards PRISMA/JBI
"""
            
            # Sauvegarder le rapport
            report_file = self.output_dir / "RAPPORT_FINAL.txt"
            with open(report_file, 'w', encoding='utf-8') as f:
                f.write(report)
            
            logger.info(f"📄 Rapport sauvegardé: {report_file}")
            return report
            
        except Exception as e:
            logger.error(f"❌ Erreur génération rapport: {e}")
            return f"❌ Erreur génération rapport: {e}"
    
    async def run_complete_pipeline(self, pmid_sources: List[str]) -> bool:
        """Exécute le pipeline complet d'analyse."""
        start_time = datetime.now()
        logger.info("🚀 DÉMARRAGE PIPELINE ANALYLIT COMPLET")
        
        try:
            # Chargement des PMIDs
            pmids = self.load_pmids_from_sources(pmid_sources)
            if not pmids:
                logger.error("❌ Aucun PMID valide trouvé")
                return False
            
            # Étape 1: Extraction
            if not await self.run_extraction(pmids):
                logger.error("❌ Échec étape 1 (extraction)")
                return False
            
            # Étape 2: Enrichissement statistique
            if not self.run_statistical_enhancement():
                logger.error("❌ Échec étape 2 (statistiques)")
                return False
            
            # Étape 3: Expansion démographique
            if not self.run_demographic_expansion():
                logger.error("❌ Échec étape 3 (démographie)")
                return False
            
            # Étape 4: Validation des artefacts
            if not self.run_artifact_validation():
                logger.error("❌ Échec étape 4 (validation)")
                return False
            
            # Étape 5: Génération PRISMA
            if not self.run_prisma_generation():
                logger.error("⚠️ Problème étape 5 (PRISMA) mais continue...")
            
            # Rapport final
            report = self.generate_final_report()
            print("\n" + report)
            
            duration = datetime.now() - start_time
            logger.info(f"✅ PIPELINE TERMINÉ avec succès en {duration}")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ ERREUR FATALE PIPELINE: {e}")
            return False

async def main():
    """Fonction principale pour exécution en ligne de commande."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Pipeline AnalyLit Complet")
    parser.add_argument("--sources", nargs="+", required=True, 
                       help="Fichiers sources (TXT, CSV, RIS)")
    parser.add_argument("--output", default="pipeline_results",
                       help="Dossier de sortie")
    parser.add_argument("--model", default="llama3",
                       help="Modèle Ollama à utiliser")
    parser.add_argument("--concurrent", type=int, default=6,
                       help="Requêtes concurrentes max")
    
    args = parser.parse_args()
    
    # Vérifier que les sources existent
    for source in args.sources:
        if not Path(source).exists():
            print(f"❌ Source non trouvée: {source}")
            sys.exit(1)
    
    # Créer et lancer le pipeline
    pipeline = AnalyLitPipeline(
        output_dir=args.output,
        model=args.model,
        max_concurrent=args.concurrent
    )
    
    success = await pipeline.run_complete_pipeline(args.sources)
    
    if success:
        print("\n🎉 PIPELINE ANALYLIT TERMINÉ AVEC SUCCÈS!")
        print(f"📁 Résultats disponibles dans: {pipeline.output_dir}")
        sys.exit(0)
    else:
        print("\n❌ PIPELINE ÉCHOUÉ - Consultez les logs pour plus de détails")
        sys.exit(1)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n⚠️ Pipeline interrompu par l'utilisateur")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Erreur fatale: {e}")
        sys.exit(1)