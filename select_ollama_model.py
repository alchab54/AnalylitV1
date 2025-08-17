#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Sélecteur de Modèle Ollama Intelligent.
Ce script interroge l'API d'Ollama, analyse les modèles disponibles
et recommande le plus pertinent en fonction de critères prédéfinis.
Il est conçu pour être utilisé à la fois comme un outil en ligne de commande
et comme un module importable par le serveur Flask.
"""

import requests
import sys
import re
from typing import List, Dict, Tuple, Optional

# --- CRITÈRES DE SÉLECTION (MODIFIABLES) ---
# L'ordre de cette liste est important : les premiers ont la priorité.
PREFERRED_ARCHITECTURES = ["llama3", "mistral", "llama2", "vicuna"]
# Taille maximale du modèle en gigaoctets pour éviter d'utiliser des modèles trop lourds.
MAX_MODEL_SIZE_GB = 16
# URL de l'API d'Ollama.
API_URL = "http://ollama:11434/api/tags"

def fetch_models() -> List[str]:
    """
    Récupère la liste des noms de modèles depuis l'API d'Ollama.
    Lève une ConnectionError si le serveur Ollama n'est pas accessible.
    """
    try:
        resp = requests.get(API_URL, timeout=5)
        resp.raise_for_status()  # Lève une exception pour les codes d'erreur HTTP
        models_data = resp.json().get("models", [])
        return [m.get("name") for m in models_data if m.get("name")]
    except requests.RequestException as e:
        print(f"❌ Erreur de connexion à Ollama : {e}", file=sys.stderr)
        raise ConnectionError("Ollama n'est pas accessible ou ne répond pas.") from e

def parse_model_info(name: str) -> Dict:
    """
    Extrait des informations structurées (architecture, taille, etc.)
    depuis le nom d'un modèle.
    """
    parts = name.split(':')
    base_name = parts[0]
    
    info = {
        "architecture": base_name,
        "size_gb": None,
        "is_chat": "chat" in name,
        "is_instruct": "instruct" in name
    }
    
    # Tente de trouver une taille comme '7b', '13b', '70b'
    size_match = re.search(r'(\d+)b', name)
    if size_match:
        info["size_gb"] = int(size_match.group(1))
        
    return info

def score_model(info: Dict) -> float:
    """
    Calcule un score de pertinence pour un modèle donné.
    Le score est basé sur l'architecture, la taille et les capacités du modèle.
    """
    score = 0.0
    
    # Bonus basé sur l'ordre de préférence de l'architecture
    for i, arch in enumerate(PREFERRED_ARCHITECTURES):
        if arch in info["architecture"]:
            score += 1.0 / (i + 1)  # Donne plus de poids aux premiers de la liste
            break
    
    if info["is_chat"] or info["is_instruct"]:
        score += 0.5
        
    # Pénalité si le modèle est plus grand que la taille maximale autorisée
    size = info.get("size_gb") or 0
    if size > MAX_MODEL_SIZE_GB:
        score -= 0.1 * (size - MAX_MODEL_SIZE_GB)
        
    return score

def select_best_model(models: List[str]) -> Optional[str]:
    """
    Sélectionne le meilleur modèle d'une liste en se basant sur le système de score.
    Retourne le nom du modèle avec le score le plus élevé.
    """
    if not models:
        return None
        
    scored_models = []
    for name in models:
        info = parse_model_info(name)
        score = score_model(info)
        scored_models.append((score, name))
    
    # Trie les modèles par score, du plus élevé au plus bas
    scored_models.sort(key=lambda x: x[0], reverse=True)
    
    return scored_models[0][1] if scored_models else None

def main():
    """
    Fonction principale pour une exécution en ligne de commande.
    Affiche la liste des modèles trouvés et celui qui est recommandé.
    """
    try:
        print("🔍 Interrogation des modèles Ollama...")
        models = fetch_models()
        
        if not models:
            print("❌ Aucun modèle trouvé sur votre instance Ollama.", file=sys.stderr)
            sys.exit(1)
        
        best_model = select_best_model(models)
        
        print("\n" + "="*50)
        print(f"📊 Modèles Disponibles : {len(models)}")
        print("="*50)
        for model in sorted(models):
            print(f"- {model}")
        
        print("\n" + "="*50)
        print(f"🏆 Modèle Recommandé : {best_model}")
        print("="*50)

    except ConnectionError as e:
        print(f"\nERREUR: {e}", file=sys.stderr)
        print("Veuillez vous assurer que l'application Ollama est en cours d'exécution.", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
