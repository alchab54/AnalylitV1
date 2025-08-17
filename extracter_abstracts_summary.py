#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Extracteur d'Abstracts depuis un export JSON Zotero.
Ce script lit un fichier JSON exporté depuis Zotero, extrait les métadonnées
clés de chaque référence, gère les doublons et sauvegarde le tout
dans un fichier CSV propre.
"""

import json
import re
import hashlib
import logging
from pathlib import Path
from datetime import datetime
import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

class ZoteroAbstractExtractor:
    def __init__(self, json_path: str):
        self.json_path = Path(json_path)
        self.stats = {"total": 0, "with_abstract": 0, "with_pmid": 0, "duplicates": 0, "errors": 0}

    def load_items(self) -> list:
        """Charge les références depuis le fichier JSON."""
        if not self.json_path.exists():
            raise FileNotFoundError(f"Le fichier {self.json_path} est introuvable.")
        
        raw_data = json.loads(self.json_path.read_text(encoding="utf-8"))
        items = raw_data.get("items", raw_data if isinstance(raw_data, list) else [])
        self.stats["total"] = len(items)
        logger.info(f"{len(items)} références chargées depuis le fichier.")
        return items

    def clean_html(self, text: str) -> str:
        """Nettoie les balises HTML et les espaces superflus."""
        text = re.sub(r"<[^>]+>", " ", text)
        return re.sub(r"\s+", " ", text).strip()

    def extract_reference_data(self, item: dict) -> dict:
        """Extrait et normalise les données pour une seule référence."""
        try:
            # Extraction PMID
            pmid_text = item.get("extra", "") + item.get("PMID", "")
            pmid_match = re.search(r"\b(\d{7,9})\b", pmid_text)
            pmid = pmid_match.group(1) if pmid_match else None
            if pmid: self.stats["with_pmid"] += 1

            # Extraction Abstract
            abstract = item.get("abstractNote", "")
            if abstract: self.stats["with_abstract"] += 1

            # Extraction Auteurs
            authors_list = []
            for creator in item.get("creators", []):
                if isinstance(creator, dict):
                    authors_list.append(f"{creator.get('lastName', '')}, {creator.get('firstName', '')}")
            authors = "; ".join(authors_list)
            
            # Extraction Année
            date_str = item.get("date", "")
            year_match = re.search(r"\b(19|20)\d{2}\b", date_str)
            year = int(year_match.group(0)) if year_match else None

            title = item.get("title", "Sans titre")
            
            # Hash pour la déduplication
            hash_base = f"{title[:50]}_{authors_list[0] if authors_list else ''}_{year or ''}"
            
            return {
                "PMID": pmid,
                "DOI": item.get("DOI", ""),
                "Title": title,
                "Authors": authors,
                "Year": year,
                "Journal": item.get("publicationTitle", ""),
                "Abstract": self.clean_html(abstract),
                "__hash": hashlib.md5(hash_base.encode()).hexdigest()
            }
        except Exception as e:
            logger.error(f"Erreur d'extraction sur une référence: {e}")
            self.stats["errors"] += 1
            return None

    def process_and_save_to_csv(self, output_filename="references_master.csv"):
        """Orchestre le processus complet et sauvegarde les résultats."""
        items = self.load_items()
        records = [self.extract_reference_data(i) for i in items if i]
        
        # Déduplication
        seen_hashes = set()
        unique_records = []
        for rec in records:
            if rec and rec["__hash"] not in seen_hashes:
                unique_records.append(rec)
                seen_hashes.add(rec["__hash"])
            elif rec:
                self.stats["duplicates"] += 1
        
        df = pd.DataFrame(unique_records)
        df = df.drop(columns=["__hash"])
        df = df.sort_values(["Year", "Title"], ascending=[False, True])
        df["ProcessedAt"] = datetime.now().isoformat(timespec="seconds")
        
        df.to_csv(output_filename, index=False, encoding="utf-8")
        logger.info(f"Fichier CSV final généré : {output_filename}")
        self.report()

    def report(self):
        """Affiche un rapport final sur le processus d'extraction."""
        print("\n--- Rapport d'Extraction Zotero ---")
        for key, value in self.stats.items():
            print(f"{key.replace('_', ' ').title():<15}: {value}")
        print("-----------------------------------")
