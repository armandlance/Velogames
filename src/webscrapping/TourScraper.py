"""
Tour de France — scraper de classements par étape
Usage:
    scraper = TourScraper(etape=21) exemple pour la dernière étape
    df_individuel = scraper.get("ite")
    df_equipes    = scraper.get("ete")
"""

import re
import json
import requests
import numpy as np
import pandas as pd
from bs4 import BeautifulSoup
from datetime import time


BASE_URL = "https://www.letour.fr"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/91.0.4472.124 Safari/537.36"
    )
}

# Types de classement disponibles
RANKING_TYPES = {
    "ite": "Individuel temps",
    "ipe": "Individuel points",
    "ime": "Individuel montagne",
    "ije": "Individuel jeunes",
    "ete": "Équipes temps",
    "ice": "Individuel combatif",
    #"iqe": "Individuel quotidien",
}


def parse_time(val: str) -> str:
    """Convertit les string de temps du Tour en temps au format HH:MM:SS."""
    val = val.strip()
    m = re.match(r"(\d+)h\s*(\d+)'\s*(\d+)''", val)
    if m:
        return time(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.match(r"(\d+)'\s*(\d+)''", val)
    if m:
        return time(0, int(m.group(1)), int(m.group(2)))
    m = re.match(r"(\d+)''", val)
    if m:
        return time(0, 0, int(m.group(1)))
    return time(0, 0, 0)  # Valeur si ni bonus ni pénalité ni temps disponible

def parse_points(val: str) -> int:
    """Convertit les points en entier"""
    val = val.strip()
    m = re.match(r"(\d+) PT", val)
    if m:
        return int(m.group(1))
    m = re.match(r"(\d+) PTS", val)
    if m:
        return int(m.group(1))
    return val


def _safe_text(cols: list, index: int, default: str = "") -> str:
    """Retourne le texte d'une cellule ou une valeur par défaut."""
    if index < len(cols):
        return cols[index].get_text(strip=True)
    return default


def _safe_time(cols: list, index: int, strip_prefix: str = "", default: str = "-") -> str:
    """Retourne un temps parsé ou une valeur par défaut."""
    raw = _safe_text(cols, index, default)
    return parse_time(raw.replace(strip_prefix, "").strip())


class TourScraper:
    """Scraper des classements d'une étape du Tour de France."""

    def __init__(self, etape: int):
        self.etape = etape
        self._urls: dict[str, str] = {}
        self._fetch_urls()

    def _fetch_urls(self) -> None:
        """Récupère les URLs AJAX pour chaque type de classement."""
        page_url = f"{BASE_URL}/fr/classements/etape-{self.etape}"
        response = requests.get(page_url, headers=HEADERS, timeout=10)
        response.raise_for_status()

        soup = BeautifulSoup(response.content, "html.parser")
        tabs = soup.find_all("span", class_="js-tabs-ranking", attrs={"data-tabs-target": "it"})
        if len(tabs) < 2:
            raise ValueError(f"Structure de page inattendue pour l'étape {self.etape}")

        ajax_stack = json.loads(tabs[1]["data-ajax-stack"])
        self._urls = {
            key: BASE_URL + ajax_stack[key]
            for key in RANKING_TYPES
            if key in ajax_stack
        }

    def get(self, ranking_type: str) -> pd.DataFrame:
        """
        Retourne le classement demandé sous forme de DataFrame.

        Args:
            ranking_type: clé parmi RANKING_TYPES ('ite', 'ipe', 'ime',
                          'ije', 'ete', 'ice', 'iqe')

        Returns:
            DataFrame avec les résultats, vide si pas de classement disponible.

        Raises:
            ValueError: si ranking_type est inconnu
            requests.HTTPError: en cas d'erreur réseau
        """
        if ranking_type not in RANKING_TYPES:
            raise ValueError(
                f"Type de classement inconnu : '{ranking_type}'. "
                f"Valeurs acceptées : {list(RANKING_TYPES.keys())}"
            )

        url = self._urls.get(ranking_type)
        if not url:
            raise ValueError(f"URL non disponible pour le type '{ranking_type}'")

        response = requests.get(url, headers=HEADERS, timeout=10)
        response.raise_for_status()

        soup = BeautifulSoup(response.content, "html.parser")

        if soup.find("p", class_="rankingTables__noResult"):
            print(f"Pas de classement disponible : {RANKING_TYPES[ranking_type]} (étape {self.etape})")
            return pd.DataFrame()

        rows = soup.find_all("tr", class_="rankingTables__row")
        parser = self._get_parser(ranking_type)
        data = [parser(row) for row in rows if parser(row) is not None]
        return pd.DataFrame(data)

    def _get_parser(self, ranking_type: str):
        """Retourne la fonction de parsing adaptée au type de classement."""
        if ranking_type == "ete":
            return self._parse_row_equipe
        elif ranking_type in ("ipe", "ime"):
            return self._parse_row_points
        elif ranking_type in ("ite", "ije"):
            return self._parse_row_temps
        else:
            return self._parse_row_combatif

    @staticmethod
    def _extract_dossard(row, cols: list) -> str:
        """Extrait le numéro de dossard depuis une ligne."""
        bib_span = cols[1].find("span", {"data-bib": True}) if len(cols) > 1 else None
        if bib_span:
            return bib_span["data-bib"].replace("#", "")
        link = row.find("a", class_="rankingTables__row__profile--name")
        if link:
            match = re.search(r"/coureur/(\d+)", link.get("href", ""))
            if match:
                return match.group(1)
        return "-"

    @staticmethod
    def _parse_row_equipe(row) -> dict | None:
        cols = row.find_all("td")
        if len(cols) < 3:
            return None
        return {
            "rank": _safe_text(cols, 0),
            "team":    _safe_text(cols, 1),
            "time":     _safe_time(cols, 2),
            "gap":     _safe_time(cols, 3, strip_prefix="+ "),
            "penalty":  _safe_time(cols, 4, strip_prefix="+ ", default="0"),
        }

    def _parse_row_temps(self, row) -> dict | None:
        cols = row.find_all("td")
        if len(cols) < 5:
            return None
        return {
            "rank": _safe_text(cols, 0),
            "race_number":  self._extract_dossard(row, cols),
            "time":    _safe_time(cols, 4),
            "gap":    _safe_time(cols, 5, strip_prefix="+ "),
            "bonus":    _safe_time(cols, 6, strip_prefix="B : ", default="0"),
            "penalty": _safe_time(cols, 7, strip_prefix="P : ", default="0"),
        }

    def _parse_row_points(self, row) -> dict | None:
        cols = row.find_all("td")
        if len(cols) < 5:
            return None
        return {
            "rank": _safe_text(cols, 0),
            "race_number":  self._extract_dossard(row, cols),
            "points":  parse_points(_safe_text(cols, 4, default="0")),
        }
    
    def _parse_row_combatif(self, row) -> dict | None:
        cols = row.find_all("td")
        if len(cols) < 2:
            return None
        return {
            "rank": _safe_text(cols, 0),
            "race_number":  self._extract_dossard(row, cols)
        }


if __name__ == "__main__":
    scraper = TourScraper(etape=21)

    for rtype, label in RANKING_TYPES.items():
        print(f"\n{'='*50}")
        print(f"  {label} ({rtype})")
        print('='*50)
        try:
            df = scraper.get(rtype)
            if not df.empty:
                print(df.head(5).to_string(index=False))
            else:
                print("  (pas de données)")
        except Exception as e:
            print(f"  Erreur : {e}")