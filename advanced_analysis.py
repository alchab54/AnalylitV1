#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Module d'Analyse et de Synthèse par IA Avancée pour AnalyLit.

Ce script fournit les fonctions de haut niveau pour interpréter les données
extraites d'un projet. Il utilise un modèle de langage (LLM) pour effectuer
des tâches complexes comme la rédaction de brouillons, la critique d'études
et l'identification de relations sémantiques entre les articles.
"""

import pandas as pd
import json
from typing import List, Dict, Any

# --- MOTEUR D'IA (LLM) ---

def call_llm(prompt: str, model_name: str = "llama3") -> str:
    """
    Fonction centralisée pour appeler un modèle de langage local via Ollama.
    NOTE : Cette fonction est une simulation. Pour une implémentation réelle,
    elle ferait une requête HTTP à l'API d'Ollama.
    """
    print(f"--- PROMPT ENVOYÉ AU LLM ({model_name}) ---")
    print(f"{prompt[:800]}...")
    print("-------------------------------------")

    # Simulation de réponses différentes basées sur le contenu du prompt
    if "synthèse narrative" in prompt.lower() or "discussion" in prompt.lower():
        return (
            "La synthèse des études analysées révèle une tendance marquée vers l'efficacité des interventions numériques, "
            "en particulier celles basées sur la Thérapie Comportementale et Cognitive (TCC), pour la réduction des symptômes "
            "dépressifs (p < 0.05 dans plusieurs études). Une divergence notable apparaît cependant concernant l'impact sur "
            "l'alliance thérapeutique ; certaines études rapportent une amélioration significative, tandis que d'autres ne "
            "trouvent aucun effet. Les limitations communes incluent des tailles d'échantillon modestes et des durées de suivi "
            "courtes. Les recherches futures devraient donc se concentrer sur des essais à plus grande échelle et à plus long terme "
            "pour évaluer la pérennité des effets et identifier les facteurs modérant la relation patient-thérapeute."
        )
    if "critique méthodologique" in prompt.lower():
        return (
            "Cette étude présente un protocole randomisé et contrôlé robuste, ce qui constitue son principal point fort. "
            "Cependant, la taille relativement faible de l'échantillon pourrait limiter la puissance statistique pour détecter "
            "des effets secondaires ou des différences dans les sous-groupes. De plus, le suivi à court terme (6 semaines) "
            "ne permet pas d'évaluer la pérennité des effets observés, une limitation reconnue par les auteurs."
        )
    if "graphe de connaissances" in prompt.lower():
        # Le LLM est instruit de retourner un JSON valide.
        return """
        {
            "relations": [
                {"source": "40262255", "target": "39743668", "type": "Méthodologie Similaire (Revue Narrative vs. Machine Learning)"},
                {"source": "40256160", "target": "39773713", "type": "Population Similaire (Adultes avec Dépression)"},
                {"source": "40262255", "target": "40256160", "type": "Thème Commun (Utilisation de l'IA en santé)"},
                {"source": "37260240", "target": "35179284", "type": "Intervention Similaire (Thérapie Numérique)"}
            ]
        }
        """
    return "Réponse générique simulée du modèle de langage."

# --- FONCTIONNALITÉS D'ANALYSE APPROFONDIE ---

def generate_discussion_draft(df: pd.DataFrame) -> str:
    """
    Génère un brouillon de la section 'Discussion' pour une revue systématique.
    """
    required_cols = ['conclusions', 'limitations', 'pmid']
    if not all(col in df.columns for col in required_cols):
        return "Erreur: Les colonnes 'conclusions', 'limitations', et 'pmid' sont requises dans le fichier de résultats."

    # Prépare des extraits concis des études pour le prompt
    excerpts = []
    for _, row in df.head(15).iterrows(): # Limite aux 15 premières études pour ne pas surcharger le prompt
        conclusion = row.get('conclusions', 'Non spécifiée')
        limitations = row.get('limitations', 'Non spécifiées')
        excerpts.append(f"Étude (PMID: {row.get('pmid', 'N/A')}):\n- Conclusion: {conclusion}\n- Limitations: {limitations}")

    prompt = f"""
    En tant qu'assistant de recherche expert, rédigez une synthèse narrative concise (environ 150-200 mots) destinée à la section "Discussion" d'une revue systématique. Votre analyse doit se baser sur les extraits d'études suivants.

    Votre synthèse doit impérativement :
    1.  Identifier les points de convergence majeurs (les résultats qui se répètent ou se complètent).
    2.  Souligner les divergences ou les contradictions notables entre les études.
    3.  Suggérer brièvement une ou deux directions pertinentes pour la recherche future, en se basant sur les limitations identifiées.

    Extraits des études à analyser :
    ---
    {''.join(excerpts)}
    ---
    Brouillon de la section Discussion :
    """
    return call_llm(prompt)

def generate_methodological_critique(study: Dict[str, Any]) -> str:
    """
    Génère une critique méthodologique concise pour une seule étude.
    """
    study_info = f"""
    - Titre: {study.get('Title', 'N/A')}
    - Type d'étude: {study.get('study_type', 'Non spécifié')}
    - Score de Risque de Biais (RoB): {study.get('risk_of_bias_score', 'Non calculé')}
    - Limitations rapportées par les auteurs: {study.get('limitations', 'Non spécifiées')}
    """
    
    prompt = f"""
    Rédigez une courte critique méthodologique (2-4 phrases) pour l'étude suivante, en adoptant le point de vue d'un chercheur évaluant un article pour une revue systématique.
    Votre critique doit évaluer la robustesse de l'étude en se basant sur les informations fournies et les standards PRISMA/JBI.

    Informations sur l'étude :
    ---
    {study_info}
    ---
    Critique méthodologique :
    """
    return call_llm(prompt)

def generate_knowledge_graph_data(df: pd.DataFrame) -> Dict[str, List[Dict]]:
    """
    Génère les données (nœuds et arêtes) pour un graphe de connaissances.
    """
    # Étape 1: Création des nœuds (un par article du projet)
    nodes = [
        {
            "id": str(row.get('pmid', f"node_{i}")),
            "title": row.get('Title', 'Sans titre')
        }
        for i, row in df.iterrows()
    ]
    
    # Étape 2: Préparation des données pour le prompt de l'IA
    study_summaries = "\n".join([
        f"ID: {node['id']}, Titre: {node['title']}" for node in nodes
    ])

    prompt = f"""
    Analysez la liste d'articles suivante et identifiez jusqu'à 5 relations significatives entre eux. Les types de relations peuvent être, par exemple, "Méthodologie Similaire", "Population Similaire", "Thème Commun", "Auteur Commun", "Résultats Contradictoires".

    Retournez UNIQUEMENT un objet JSON valide contenant une seule clé "relations". La valeur de cette clé doit être une liste d'objets. Chaque objet doit avoir trois clés : "source" (ID de l'article source), "target" (ID de l'article cible), et "type" (une courte description de la relation).

    Articles à analyser :
    ---
    {study_summaries}
    ---
    JSON des relations :
    """
    
    # Étape 3: Appel de l'IA et parsing de la réponse JSON
    response_text = call_llm(prompt)
    try:
        relations_data = json.loads(response_text)
        edges = relations_data.get("relations", [])
        # Valider que les IDs dans les arêtes existent dans les nœuds
        node_ids = {node['id'] for node in nodes}
        edges = [edge for edge in edges if edge.get('source') in node_ids and edge.get('target') in node_ids]
    except (json.JSONDecodeError, TypeError):
        print("Avertissement: La réponse du LLM pour le graphe n'était pas un JSON valide.")
        edges = []

    return {"nodes": nodes, "edges": edges}
