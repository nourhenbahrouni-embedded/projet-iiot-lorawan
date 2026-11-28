"""
Vérifier le contenu de la base de données (sans dashboard).

Utilisation :
    python couche4/lire_base.py
"""
import sqlite3

from base_donnees import CHEMIN_BASE

connexion = sqlite3.connect(CHEMIN_BASE)

nb = connexion.execute("SELECT COUNT(*) FROM mesures").fetchone()[0]
print(f"Base : {CHEMIN_BASE}")
print(f"Nombre de fenêtres enregistrées : {nb}\n")

print("Les 5 dernières mesures :")
for ligne in connexion.execute(
        "SELECT horodatage, capteur, rms, kurtosis, etat, diagnostic "
        "FROM mesures ORDER BY id DESC LIMIT 5"):
    h, c, rms, k, etat, diag = ligne
    print(f"  {h} | {c} | RMS {rms:.3f} g | Kurt {k:.1f} | {etat:6s} | {diag}")

print("\nJournal des alertes :")
for h, c, t, m in connexion.execute(
        "SELECT horodatage, capteur, type, message FROM evenements ORDER BY id"):
    print(f"  {h} | {c} | {t:12s} | {m}")

spectre = connexion.execute("SELECT capteur, horodatage FROM dernier_spectre").fetchall()
print(f"\nSpectres enregistrés : {spectre}")