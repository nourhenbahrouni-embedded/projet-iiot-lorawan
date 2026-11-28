import struct
import numpy as np
from scipy.io import loadmat

ECHANTILLONS_PAR_BLOC = 100   # 100 mesures par message
FACTEUR = 1000                # -0.0830 g  ->  -83


def encoder_bloc(numero, mesures):
    """100 mesures (en g) -> 203 octets prêts à être envoyés."""
    entiers = np.round(mesures * FACTEUR)
    entiers = np.clip(entiers, -32768, 32767).astype(">i2")   # entier sur 2 octets
    entete = struct.pack(">BH", 0x01, numero % 65536)          # type (1 octet) + numéro (2 octets)
    return entete + entiers.tobytes()


def decoder_bloc(payload):
    """L'inverse : 203 octets -> (numéro, 100 mesures en g)."""
    type_msg, numero = struct.unpack(">BH", payload[:3])
    entiers = np.frombuffer(payload[3:], dtype=">i2")
    return numero, entiers / FACTEUR


# Petit test : on encode le premier bloc du fichier 105, puis on le décode
if __name__ == "__main__":
    signal = loadmat("data/105.mat")["X105_DE_time"].ravel()
    bloc = signal[:ECHANTILLONS_PAR_BLOC]

    payload = encoder_bloc(0, bloc)
    print("Taille du message :", len(payload), "octets (maximum LoRaWAN : 222)")
    print("Début du message en hexadécimal :", payload[:11].hex(" "))

    numero, retour = decoder_bloc(payload)
    print("Numéro du bloc décodé :", numero)
    print("5 mesures d'origine :", np.round(bloc[:5], 4))
    print("5 mesures décodées  :", retour[:5])
    print("Erreur maximale :", round(float(np.max(np.abs(retour - bloc))), 4), "g")