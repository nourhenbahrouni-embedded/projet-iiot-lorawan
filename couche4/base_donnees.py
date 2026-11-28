"""
Enregistrement des résultats dans une base de données SQLite (un simple fichier).

3 tables :
  mesures         : une ligne par fenêtre analysée (indicateurs + état + diagnostic)
  evenements      : le début et la fin de chaque alerte (le "journal de bord")
  dernier_spectre : le spectre d'enveloppe le plus récent de chaque capteur
"""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

# Le fichier de la base, à la racine du projet (Projet_IOT/donnees_iiot.db)
CHEMIN_BASE = Path(__file__).resolve().parent.parent / "donnees_iiot.db"


def connecter():
    """Ouvre la base (la crée si besoin) et prépare les 3 tables."""
    connexion = sqlite3.connect(CHEMIN_BASE, check_same_thread=False)
    connexion.execute("PRAGMA journal_mode=WAL")   # lecture (dashboard) et écriture en même temps
    connexion.executescript("""
        CREATE TABLE IF NOT EXISTS mesures (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            horodatage     TEXT,
            capteur        TEXT,
            rms            REAL,
            crete          REAL,
            facteur_crete  REAL,
            kurtosis       REAL,
            etat           TEXT,
            diagnostic     TEXT
        );
        CREATE TABLE IF NOT EXISTS evenements (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            horodatage  TEXT,
            capteur     TEXT,
            type        TEXT,
            message     TEXT
        );
        CREATE TABLE IF NOT EXISTS dernier_spectre (
            capteur     TEXT PRIMARY KEY,
            horodatage  TEXT,
            frequences  TEXT,
            amplitudes  TEXT
        );
    """)
    return connexion


def maintenant():
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def enregistrer_mesure(connexion, capteur, rms, crete, facteur_crete, kurt, etat, diagnostic):
    connexion.execute(
        "INSERT INTO mesures (horodatage, capteur, rms, crete, facteur_crete, kurtosis, etat, diagnostic) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (maintenant(), capteur, rms, crete, facteur_crete, kurt, etat, diagnostic))
    connexion.commit()


def enregistrer_evenement(connexion, capteur, type_evenement, message):
    connexion.execute(
        "INSERT INTO evenements (horodatage, capteur, type, message) VALUES (?, ?, ?, ?)",
        (maintenant(), capteur, type_evenement, message))
    connexion.commit()


def enregistrer_spectre(connexion, capteur, frequences, amplitudes):
    """On ne garde que la zone utile (0 à 400 Hz) ; le nouveau spectre remplace l'ancien."""
    zone = frequences <= 400
    connexion.execute(
        "INSERT OR REPLACE INTO dernier_spectre (capteur, horodatage, frequences, amplitudes) "
        "VALUES (?, ?, ?, ?)",
        (capteur, maintenant(),
         json.dumps(frequences[zone].round(1).tolist()),
         json.dumps(amplitudes[zone].round(5).tolist())))
    connexion.commit()