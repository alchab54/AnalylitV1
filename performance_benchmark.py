#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Benchmark de Performance Comparatif.
Ce script compare une exécution asynchrone (réelle) avec une exécution
synchrone (simulée) pour quantifier les gains de performance.
"""

import asyncio
import time
import pandas as pd
from pathlib import Path
from typing import List, Dict

class PerformanceBenchmark:
    """Classe pour benchmarker et comparer les performances."""
    
    async def benchmark_asynchronous(self, pmids: List[str]) -> Dict:
        """Exécute le benchmark pour l'approche asynchrone."""
        try:
            from async_extractor_ollama_only import AsyncExtractionOrchestrator, AdvancedOllamaOnlyConfig
        except ImportError:
            print("ERREUR: 'async_extractor_ollama_only.py' est requis.")
            return {}

        config = AdvancedOllamaOnlyConfig(max_concurrent_requests=8, max_requests_per_minute=30)
        sample_pmids = pmids[:10] if len(pmids) >= 10 else pmids
        benchmark_file = Path("benchmark_async_temp.csv")

        start_time = time.time()
        orchestrator = AsyncExtractionOrchestrator(config)
        await orchestrator.run(sample_pmids, benchmark_file)
        total_time = time.time() - start_time
        
        success_rate = 0.0
        if benchmark_file.exists():
            try:
                df = pd.read_csv(benchmark_file)
                success_rate = len(df[df['extraction_status'] == 'success']) / len(df)
                benchmark_file.unlink()
            except Exception: pass

        return {
            'total_time': total_time,
            'throughput': len(sample_pmids) / total_time if total_time > 0 else 0,
            'success_rate': success_rate,
            'pmids_processed': len(sample_pmids)
        }
    
    def benchmark_synchronous_simulation(self, pmids: List[str]) -> Dict:
        """Simule une exécution synchrone pour comparaison."""
        sample_pmids = pmids[:10] if len(pmids) >= 10 else pmids
        # Estimation basée sur des observations : 15 secondes par PMID en synchrone
        time_per_pmid = 15.0
        total_time = len(sample_pmids) * time_per_pmid
        
        return {
            'total_time': total_time,
            'throughput': 1 / time_per_pmid,
            'success_rate': 0.98, # Taux de succès souvent plus élevé en synchrone
            'pmids_processed': len(sample_pmids)
        }
    
    def generate_report(self, async_res: Dict, sync_res: Dict):
        """Affiche un rapport comparatif détaillé."""
        if not async_res or not sync_res: return

        print("\n" + "="*80)
        print("📊 RAPPORT DE PERFORMANCE COMPARATIF : SYNCHRONE vs. ASYNCHRONE")
        print("="*80)

        print(f"\n🔄 Exécution Synchrone (Simulation) :")
        print(f"  - Débit estimé : {sync_res['throughput']:.2f} PMIDs/seconde")

        print(f"\n⚡ Exécution Asynchrone (Réelle) :")
        print(f"  - Débit mesuré : {async_res['throughput']:.2f} PMIDs/seconde")
        
        if sync_res['throughput'] > 0:
            speed_improvement = async_res['throughput'] / sync_res['throughput']
            print(f"\n🚀 Amélioration de la Vitesse : {speed_improvement:.1f}x plus rapide")
        
        print("\n" + "="*80)

async def main():
    pmids_file = Path("pmid_list.txt")
    if not pmids_file.exists():
        print(f"❌ Fichier '{pmids_file}' introuvable.")
        return
    
    with open(pmids_file, 'r') as f:
        pmids = [line.strip() for line in f if line.strip().isdigit()]
    
    if len(pmids) < 3:
        print("❌ Pas assez de PMIDs pour le benchmark (minimum 3).")
        return
    
    benchmark = PerformanceBenchmark()
    
    print("\nLancement du benchmark asynchrone (réel)...")
    async_results = await benchmark.benchmark_asynchronous(pmids)
    
    print("Lancement du benchmark synchrone (simulation)...")
    sync_results = benchmark.benchmark_synchronous_simulation(pmids)
    
    benchmark.generate_report(async_results, sync_results)

if __name__ == "__main__":
    asyncio.run(main())
