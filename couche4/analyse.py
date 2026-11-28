import base64
import json
import sys
from collections import deque
from pathlib import Path

import numpy as np
import paho.mqtt.client as mqtt
from scipy.stats import kurtosis

# On réutilise decoder_bloc() écrit à l'étape 8, qui se trouve dans le dossier couche1
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "couche1"))
from payload import decoder_bloc  # noqa: E402
from regles import MoteurRegles     # noqa: E402  (fichier regles.py, dans couche4)
from diagnostic import identifier_defaut, spectre_enveloppe  # noqa: E402
import base_donnees as bd  # noqa: E402  (fichier base_donnees.py, dans couche4)

BROKER = "localhost"
PORT = 1883
APPLICATION_ID = "38d957d2-e677-4b68-a06b-d14e1c806bd7"
SUJET = f"application/{APPLICATION_ID}/device/+/event/up"

TAILLE_PAYLOAD = 203  # 3 octets d'en-tête + 100 mesures x 2 octets
BLOCS_PAR_FENETRE = 12  # 12 blocs x 100 mesures = 1200 mesures = 0,1 s de signal
FENETRES_FFT = 5        # la FFT utilise les 5 dernières fenêtres = 0,5 s (précision 2 Hz)

fenetre = []           # les blocs reçus, en attente d'être analysés ensemble
bloc_attendu = None    # numéro du prochain bloc attendu (pour repérer les trous)
numero_fenetre = 0     # compteur de fenêtres analysées
moteur = MoteurRegles()  # le "cerveau" qui décide NORMAL / ALERTE
historique = deque(maxlen=FENETRES_FFT)  # les 5 dernières fenêtres (la plus ancienne sort seule)
etat_precedent = "NORMAL"                # pour repérer le début et la fin d'une alerte
connexion = bd.connecter()               # la base de données SQLite


def indicateurs(signal):
    """Calcule les indicateurs d'une fenêtre de vibrations (en g)."""
    rms = float(np.sqrt(np.mean(signal ** 2)))    # énergie moyenne de la vibration
    crete = float(np.max(np.abs(signal)))         # le plus grand "coup"
    facteur_crete = crete / rms                   # coup le plus fort / niveau moyen
    kurt = float(kurtosis(signal, fisher=False))  # environ 3 = normal, plus = chocs
    return rms, crete, facteur_crete, kurt


def quand_connecte(client, userdata, flags, reason_code, properties):
    print("Connecté à Mosquitto :", reason_code)
    client.subscribe(SUJET)
    print(f"Base de données : {bd.CHEMIN_BASE}")
    print("En attente des vibrations... (Ctrl + C pour arrêter)\n")


def quand_message(client, userdata, msg):
    global bloc_attendu, numero_fenetre, etat_precedent
    evenement = json.loads(msg.payload)
    octets = base64.b64decode(evenement["data"])

    # On ignore ce qui n'est pas un bloc de vibrations (ex. le message "hello" de l'étape 20)
    if len(octets) != TAILLE_PAYLOAD:
        print(f"Message ignoré ({len(octets)} octets au lieu de {TAILLE_PAYLOAD})")
        return

    numero, mesures = decoder_bloc(octets)          # 203 octets -> 100 mesures en g
    capteur = evenement.get("deviceInfo", {}).get("deviceName", "inconnu")

    # Un bloc manquant ou un capteur qui redémarre : on recommence une fenêtre propre
    if bloc_attendu is not None and numero != bloc_attendu:
        print(f"  (bloc {numero} reçu au lieu du {bloc_attendu} : nouvelle fenêtre)")
        fenetre.clear()
        historique.clear()   # le signal n'est plus continu : on repart de zéro pour la FFT
    bloc_attendu = (numero + 1) % 65536

    fenetre.append(mesures)

    # Quand la fenêtre est pleine : on assemble les 12 blocs et on analyse
    if len(fenetre) == BLOCS_PAR_FENETRE:
        signal = np.concatenate(fenetre)            # 12 x 100 -> 1200 mesures
        fenetre.clear()
        numero_fenetre += 1
        historique.append(signal)
        rms, crete, facteur_crete, kurt = indicateurs(signal)

        # 1) Le moteur de règles décide
        etat, explication = moteur.evaluer({"rms": rms, "kurtosis": kurt})

        # 2) Le spectre d'enveloppe (dès qu'on a 0,5 s de signal continu)
        diagnostic = ""
        if len(historique) == FENETRES_FFT:
            signal_long = np.concatenate(historique)
            frequences, amplitudes = spectre_enveloppe(signal_long)
            bd.enregistrer_spectre(connexion, capteur, frequences, amplitudes)
            if etat == "ALERTE":
                diagnostic, _ = identifier_defaut(signal_long)
        elif etat == "ALERTE":
            diagnostic = f"en attente de signal ({len(historique)}/{FENETRES_FFT} fenêtres)"

        # 3) On enregistre la fenêtre, et le début ou la fin d'une alerte
        bd.enregistrer_mesure(connexion, capteur, rms, crete, facteur_crete, kurt, etat, diagnostic)
        if etat != etat_precedent:
            type_evenement = "DEBUT_ALERTE" if etat == "ALERTE" else "FIN_ALERTE"
            bd.enregistrer_evenement(connexion, capteur, type_evenement, explication)
            etat_precedent = etat

        # 4) Une seule ligne par fenêtre dans le terminal
        symbole = "!!!" if etat == "ALERTE" else "OK "
        print(f"[{symbole}] Fenêtre {numero_fenetre:3d} | RMS {rms:.3f} g | Kurt {kurt:4.1f} | "
              f"{etat:6s} | {diagnostic or explication}")


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = quand_connecte
client.on_message = quand_message
client.connect(BROKER, PORT)

try:
    client.loop_forever()
except KeyboardInterrupt:
    print("Arrêt demandé.")
    client.disconnect()