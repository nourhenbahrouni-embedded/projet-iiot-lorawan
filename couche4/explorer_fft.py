"""
Étape 27 - Comprendre la FFT et le spectre d'enveloppe (hors ligne, sans MQTT).

Pour chaque scénario, on prend 0,5 s de signal et on trace :
  - à gauche : le spectre FFT "brut" (toutes les fréquences, 0 à 6000 Hz)
  - à droite : le spectre d'ENVELOPPE (le rythme des chocs, 0 à 400 Hz)
Les traits pointillés marquent les fréquences signatures des 3 défauts.

Utilisation (depuis le dossier Projet_IOT) :
    python couche4/explorer_fft.py
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import butter, hilbert, sosfiltfilt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "couche1"))
from node_simulator import FS, charger_signal  # noqa: E402

DUREE = 0.5                       # secondes analysées
N = int(DUREE * FS)               # 6000 mesures -> résolution de 1/0,5 = 2 Hz
VITESSE_TR_S = 1797 / 60          # vitesse du moteur : environ 30 tours par seconde

# Fréquences signatures du roulement SKF 6205 (multiplicateurs donnés par CWRU)
SIGNATURES = {
    "bague_ext": 3.5848 * VITESSE_TR_S,   # environ 107 Hz
    "bille":     4.7135 * VITESSE_TR_S,   # environ 141 Hz
    "bague_int": 5.4152 * VITESSE_TR_S,   # environ 162 Hz
}
COULEURS = {"bague_ext": "tab:green", "bille": "tab:orange", "bague_int": "tab:red"}


def spectre(x):
    """FFT : amplitude de chaque fréquence présente dans le signal x."""
    amplitudes = np.abs(np.fft.rfft(x * np.hanning(len(x)))) / len(x) * 2
    frequences = np.fft.rfftfreq(len(x), d=1 / FS)
    return frequences, amplitudes


def spectre_enveloppe(x, bande=(2000, 5000)):
    """Spectre d'enveloppe : filtre la 'sonnerie' des chocs, prend son contour, puis FFT."""
    filtre = butter(4, bande, btype="bandpass", fs=FS, output="sos")
    sonnerie = sosfiltfilt(filtre, x)            # 1) on garde la zone 2-5 kHz
    enveloppe = np.abs(hilbert(sonnerie))        # 2) le contour des "coups"
    enveloppe -= enveloppe.mean()                # 3) on retire la valeur moyenne
    return spectre(enveloppe)                    # 4) FFT du contour


def scores(frequences, amplitudes):
    """Pour chaque défaut : hauteur du pic près de sa fréquence, comparée au bruit de fond."""
    zone = (frequences > 60) & (frequences < 400)
    bruit = np.median(amplitudes[zone])
    return {nom: float(amplitudes[np.abs(frequences - f) <= 4].max() / bruit)
            for nom, f in SIGNATURES.items()}


def main():
    scenarios = ["sain", "bague_int", "bille", "bague_ext"]
    fig, axes = plt.subplots(len(scenarios), 2, figsize=(13, 11))

    print(f"Fréquences signatures : " +
          ", ".join(f"{nom} = {f:.0f} Hz" for nom, f in SIGNATURES.items()) + "\n")
    print(f"{'Scénario':<11}" + "".join(f"{nom:>12}" for nom in SIGNATURES) + "   pic le plus fort")

    for ligne, nom in enumerate(scenarios):
        x = charger_signal(nom)[:N]

        f, a = spectre(x)
        axes[ligne, 0].plot(f, a, linewidth=0.6)
        axes[ligne, 0].set_title(f"{nom} : spectre FFT brut", fontsize=10)
        axes[ligne, 0].set_xlim(0, FS / 2)

        fe, ae = spectre_enveloppe(x)
        axes[ligne, 1].plot(fe, ae, linewidth=0.8, color="tab:purple")
        for defaut, freq in SIGNATURES.items():
            axes[ligne, 1].axvline(freq, color=COULEURS[defaut], linestyle="--", linewidth=1, label=defaut)
        axes[ligne, 1].set_title(f"{nom} : spectre d'enveloppe", fontsize=10)
        axes[ligne, 1].set_xlim(0, 400)

        s = scores(fe, ae)
        zone = (fe > 60) & (fe < 400)
        pic = fe[zone][np.argmax(ae[zone])]
        print(f"{nom:<11}" + "".join(f"{v:>12.1f}" for v in s.values()) + f"   {pic:.0f} Hz")

    axes[0, 1].legend(fontsize=8)
    for ax in axes[-1]:
        ax.set_xlabel("Fréquence (Hz)")
    fig.tight_layout()
    fig.savefig("spectres_fft.png", dpi=110)
    print("\nFigure enregistrée : spectres_fft.png")
    plt.show()


if __name__ == "__main__":
    main()