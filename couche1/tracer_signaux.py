import numpy as np
import matplotlib.pyplot as plt
from scipy.io import loadmat

# Les 2 fichiers à comparer : (nom du fichier, nom de la variable, fréquence, titre)
fichiers = [
    ("data/97.mat",  "X097_DE_time", 48000, "Roulement SAIN"),
    ("data/105.mat", "X105_DE_time", 12000, "Roulement ABÎMÉ (bague intérieure)"),
]

duree = 0.1  # on affiche 0,1 seconde de signal (100 millisecondes)

fig, axes = plt.subplots(2, 1, figsize=(11, 6), sharey=True)

for ax, (chemin, variable, fs, titre) in zip(axes, fichiers):
    signal = loadmat(chemin)[variable].ravel()
    n = int(duree * fs)                 # nombre de mesures dans 0,1 s
    temps_ms = np.arange(n) / fs * 1000 # axe du temps en millisecondes
    ax.plot(temps_ms, signal[:n], linewidth=0.8)
    ax.set_title(titre)
    ax.set_xlabel("Temps (ms)")
    ax.set_ylabel("Accélération (g)")
    ax.grid(alpha=0.3)

plt.tight_layout()
plt.savefig("comparaison_sain_abime.png", dpi=120)  # image pour le rapport
plt.show()                                          # ouvre une fenêtre