"""
Diagnostic du TYPE de défaut par spectre d'enveloppe (méthode de l'étape 27).

On cherche un pic net à l'une des fréquences signatures du roulement :
  bague extérieure ~107 Hz, bille ~141 Hz, bague intérieure ~162 Hz.
Le type n'est annoncé que si le pic est clair ; sinon "indéterminé".
"""
import numpy as np
from scipy.signal import butter, hilbert, sosfiltfilt

FS = 12000                        # fréquence d'échantillonnage (mesures par seconde)
VITESSE_TR_S = 1797 / 60          # vitesse du moteur : environ 30 tours par seconde

SIGNATURES = {                    # multiplicateurs du roulement SKF 6205 (source CWRU)
    "bague_ext": 3.5848 * VITESSE_TR_S,   # ~107 Hz
    "bille":     4.7135 * VITESSE_TR_S,   # ~141 Hz
    "bague_int": 5.4152 * VITESSE_TR_S,   # ~162 Hz
}
NOMS = {"bague_ext": "bague extérieure", "bille": "bille", "bague_int": "bague intérieure"}

SCORE_MIN = 10      # le pic doit être au moins 10 fois plus haut que le bruit de fond
RAPPORT_MIN = 2     # ... et au moins 2 fois plus haut que le 2e meilleur candidat


def spectre_enveloppe(x, bande=(2000, 5000)):
    """Filtre 2-5 kHz -> contour (Hilbert) -> FFT du contour."""
    filtre = butter(4, bande, btype="bandpass", fs=FS, output="sos")
    enveloppe = np.abs(hilbert(sosfiltfilt(filtre, x)))
    enveloppe -= enveloppe.mean()
    amplitudes = np.abs(np.fft.rfft(enveloppe * np.hanning(len(enveloppe)))) / len(enveloppe) * 2
    frequences = np.fft.rfftfreq(len(enveloppe), d=1 / FS)
    return frequences, amplitudes


def scores(frequences, amplitudes):
    """Hauteur du pic près de chaque fréquence signature, divisée par le bruit de fond."""
    zone = (frequences > 60) & (frequences < 400)
    bruit = np.median(amplitudes[zone])
    return {nom: float(amplitudes[np.abs(frequences - f) <= 4].max() / bruit)
            for nom, f in SIGNATURES.items()}


def identifier_defaut(signal):
    """Renvoie (phrase de diagnostic, dictionnaire des scores)."""
    s = scores(*spectre_enveloppe(signal))
    classement = sorted(s.items(), key=lambda paire: paire[1], reverse=True)
    (meilleur, score1), (_, score2) = classement[0], classement[1]

    if score1 >= SCORE_MIN and score1 >= RAPPORT_MIN * score2:
        return (f"défaut probable : {NOMS[meilleur]} "
                f"(pic à {SIGNATURES[meilleur]:.0f} Hz, score {score1:.0f})"), s
    return "type de défaut indéterminé (aucun pic net dans le spectre)", s