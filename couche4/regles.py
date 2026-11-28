"""
Le moteur de règles : décide automatiquement si la machine est NORMALE ou en ALERTE.

Deux idées pour éviter les fausses alertes :
  1. HYSTÉRÉSIS : on déclenche l'alerte au-dessus d'un seuil "alerte",
     mais on ne l'éteint qu'en dessous d'un seuil "retour", plus bas.
     Entre les deux, on garde l'état actuel (comme un thermostat).
  2. CONFIRMATION : il faut plusieurs fenêtres anormales D'AFFILÉE
     pour déclencher l'alerte (et plusieurs normales pour l'éteindre).
     Un seul pic isolé ne suffit pas.
"""

# Seuils choisis à partir de nos mesures :
#   sain   : RMS ~ 0.07 g, Kurtosis ~ 3
#   abîmé  : RMS ~ 0.29 g, Kurtosis ~ 5.5
SEUILS = {
    "rms":      {"alerte": 0.10, "retour": 0.09},   # environ 1,4x et 1,25x la référence saine (0,072 g)
    "kurtosis": {"alerte": 4.0,  "retour": 3.5},
}
FENETRES_CONFIRMATION = 2   # nombre de fenêtres consécutives pour changer d'état


class MoteurRegles:
    def __init__(self):
        self.etat = "NORMAL"
        self.compteur = 0       # fenêtres consécutives qui poussent vers l'autre état

    def evaluer(self, valeurs: dict) -> tuple[str, str]:
        """Reçoit les indicateurs d'une fenêtre, renvoie (état, explication)."""
        depassements = [nom for nom, s in SEUILS.items() if valeurs[nom] > s["alerte"]]
        tout_revenu = all(valeurs[nom] < s["retour"] for nom, s in SEUILS.items())

        if self.etat == "NORMAL":
            if depassements:
                self.compteur += 1
                if self.compteur >= FENETRES_CONFIRMATION:
                    self.etat, self.compteur = "ALERTE", 0
                    return self.etat, "ALERTE DÉCLENCHÉE : " + ", ".join(depassements) + " trop élevé(s)"
                return self.etat, (f"anomalie ({', '.join(depassements)}) - "
                                   f"confirmation {self.compteur}/{FENETRES_CONFIRMATION}")
            self.compteur = 0
            return self.etat, "tout est normal"

        # self.etat == "ALERTE"
        if tout_revenu:
            self.compteur += 1
            if self.compteur >= FENETRES_CONFIRMATION:
                self.etat, self.compteur = "NORMAL", 0
                return self.etat, "fin de l'alerte : toutes les valeurs sont revenues sous les seuils de retour"
            return self.etat, f"valeurs revenues - confirmation {self.compteur}/{FENETRES_CONFIRMATION}"
        self.compteur = 0
        return self.etat, "alerte maintenue"