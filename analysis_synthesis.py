#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Module d'Analyse et de Synthèse par IA pour AnalyLit.
Contient les fonctions pour générer des synthèses narratives,
analyser les thèmes récurrents et évaluer la qualité des études.
"""

import pandas as pd
from typing import List, Dict, Any

# Simule un appel à un LLM. Dans une application réelle, vous utiliseriez
# votre fonction call_gemini ou un appel à l'API Ollama.
def call_llm_for_synthesis(prompt: str) -> str:
    """Fonction de simulation pour les appels LLM."""
    print(f"--- PROMPT ENVOYÉ AU LLM ---\n{prompt[:500]}...\n--------------------------")
    if "synthèse narrative" in prompt.lower():
        return (
            "La synthèse des études indique une convergence claire vers l'efficacité des interventions numériques, "
            "notamment celles basées sur la TCC, pour réduire les symptômes dépressifs (p < 0.05). "
            "Une divergence notable concerne l'impact sur l'alliance thérapeutique, certaines études rapportant une amélioration "
            "tandis que d'autres ne trouvent aucun effet significatif. Les recherches futures devraient se concentrer sur "
            "les facteurs modérant cette relation."
        )
    if "thèmes récurrents" in prompt.lower():
        return "1. Alliance Thérapeutique\n2. Engagement Patient\n3. Modèle Prédictif\n4. Intervention Numérique\n5. Santé Mentale"
    return "Réponse simulée du LLM."

def generate_narrative_synthesis(conclusions: List[str]) -> str:
    """
    Génère un paragraphe de synthèse narrative à partir des conclusions de plusieurs études.
    """
    if not conclusions:
        return "Aucune conclusion disponible pour générer une synthèse."

    combined_conclusions = "\n\n---\n\n".join(conclusions)
    
    prompt = f"""
    En tant qu'assistant de recherche, rédigez une synthèse narrative concise (environ 100-150 mots) 
    basée sur les conclusions des études suivantes. Votre synthèse doit :
    1. Identifier les points de convergence majeurs (résultats similaires ou complémentaires).
    2. Souligner les divergences ou contradictions notables.
    3. Suggérer brièvement une direction pour les recherches futures.

    Voici les conclusions à synthétiser :
    ---
    {combined_conclusions}
    ---
    Synthèse narrative :
    """
    
    return call_llm_for_synthesis(prompt)

def analyze_themes(abstracts: List[str]) -> List[str]:
    """
    Identifie les thèmes récurrents à partir d'une liste d'abstracts.
    """
    if not abstracts:
        return []

    combined_abstracts = "\n\n".join(abstracts)
    
    prompt = f"""
    Analysez le corpus de résumés scientifiques suivant et identifiez les 5 à 7 thèmes de recherche 
    les plus récurrents et significatifs. Ne fournissez aucune explication, juste une liste numérotée des thèmes.

    Corpus :
    {combined_abstracts}

    Thèmes récurrents :
    """
    
    response = call_llm_for_synthesis(prompt)
    # Nettoie la réponse pour extraire les thèmes
    themes = [line.split('.', 1)[1].strip() for line in response.split('\n') if '.' in line]
    return themes

def analyze_study_quality(df: pd.DataFrame) -> List[Dict[str, Any]]:
    """
    Prépare les données pour la visualisation de la qualité des études.
    """
    if 'risk_of_bias_score' not in df.columns:
        return []
        
    # S'assure que le score est numérique, gère les erreurs
    df['risk_of_bias_score'] = pd.to_numeric(df['risk_of_bias_score'], errors='coerce').fillna(0)
    
    quality_data = df[['pmid', 'Title', 'risk_of_bias_score']].copy()
    quality_data = quality_data.sort_values(by='risk_of_bias_score', ascending=False)
    
    return quality_data.to_dict('records')
