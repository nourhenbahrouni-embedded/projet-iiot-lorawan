from scipy.io import loadmat

# 1) Ouvrir le fichier du roulement avec défaut bague intérieure
contenu = loadmat("data/105.mat")

# 2) Afficher la liste des variables contenues dans le fichier
print("Variables dans le fichier :")
for nom, valeur in contenu.items():
    if not nom.startswith("__"):
        print("  -", nom, getattr(valeur, "shape", ""))

# 3) Récupérer le signal de vibration côté moteur (DE = Drive End)
signal = contenu["X105_DE_time"].ravel()
fs = 12000  # fréquence d'échantillonnage : 12 000 mesures par seconde

# 4) Afficher quelques informations
print()
print("Nombre de mesures :", len(signal))
print("Durée :", round(len(signal) / fs, 2), "secondes")
print("10 premières valeurs (en g) :", signal[:10])