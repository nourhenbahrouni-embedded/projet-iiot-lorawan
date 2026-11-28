"""
Couche 5 - Tableau de bord de supervision (Streamlit).

Lit la base SQLite remplie par couche4/analyse.py et affiche, en temps réel :
  - l'état de la machine (NORMAL / ALERTE) et le diagnostic
  - l'évolution du RMS et du Kurtosis avec leurs seuils
  - le dernier spectre d'enveloppe avec les fréquences des défauts
  - le journal des alertes

Lancement (depuis le dossier Projet_IOT) :
    streamlit run couche5/dashboard.py
"""
import json
import sqlite3
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

# On réutilise les seuils et les fréquences définis dans la couche 4 (une seule source de vérité)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "couche4"))
from base_donnees import CHEMIN_BASE  # noqa: E402
from diagnostic import NOMS, SIGNATURES  # noqa: E402
from regles import SEUILS  # noqa: E402

st.set_page_config(page_title="Surveillance vibratoire I-IoT", page_icon="⚙️", layout="wide")


def lire(requete, parametres=()):
    """Exécute une requête SQL et renvoie le résultat sous forme de tableau pandas."""
    with sqlite3.connect(CHEMIN_BASE) as connexion:
        return pd.read_sql_query(requete, connexion, params=parametres)


def courbe_avec_seuils(donnees, colonne, titre, unite, seuils):
    """Courbe d'un indicateur + 2 lignes horizontales : seuil d'alerte (rouge) et de retour (orange)."""
    base = alt.Chart(donnees).encode(x=alt.X("id:Q", title="Fenêtre"))
    ligne = base.mark_line(point=True, color="#534AB7").encode(
        y=alt.Y(f"{colonne}:Q", title=unite),
        tooltip=["horodatage", alt.Tooltip(f"{colonne}:Q", format=".3f"), "etat"])
    lignes_seuils = alt.Chart(pd.DataFrame([
        {"valeur": seuils["alerte"], "seuil": "alerte"},
        {"valeur": seuils["retour"], "seuil": "retour"},
    ])).mark_rule(strokeDash=[6, 4]).encode(
        y="valeur:Q",
        color=alt.Color("seuil:N", scale=alt.Scale(domain=["alerte", "retour"],
                                                   range=["#E24B4A", "#EF9F27"]),
                        legend=alt.Legend(title="Seuils")))
    return (ligne + lignes_seuils).properties(title=titre, height=260)


# ---------- En-tête ----------
st.title("⚙️ Surveillance vibratoire des roulements")
st.caption("Chaîne I-IoT simulée : dataset CWRU → LoRaWAN (OTAA, AES-128) → ChirpStack → MQTT → analyse Python")

if not CHEMIN_BASE.exists():
    st.warning(f"Base introuvable : {CHEMIN_BASE}. Lancez d'abord couche4/analyse.py.")
    st.stop()

capteurs = lire("SELECT DISTINCT capteur FROM mesures")["capteur"].tolist()
if not capteurs:
    st.info("Aucune mesure pour l'instant : lancez le capteur virtuel.")
    st.stop()

with st.sidebar:
    st.header("Réglages")
    capteur = st.selectbox("Capteur", capteurs)
    nb_fenetres = st.slider("Fenêtres affichées", 20, 500, 120, step=10)
    st.markdown("**Seuils actuels**")
    st.markdown(f"- RMS : alerte {SEUILS['rms']['alerte']} g, retour {SEUILS['rms']['retour']} g\n"
                f"- Kurtosis : alerte {SEUILS['kurtosis']['alerte']}, retour {SEUILS['kurtosis']['retour']}")


@st.fragment(run_every=2)   # cette partie de la page se rafraîchit toute seule toutes les 2 s
def tableau_de_bord():
    mesures = lire("SELECT * FROM mesures WHERE capteur = ? ORDER BY id DESC LIMIT ?",
                   (capteur, nb_fenetres)).sort_values("id")
    derniere = mesures.iloc[-1]

    # ---------- 1) État actuel ----------
    if derniere["etat"] == "ALERTE":
        st.error(f"### 🚨 ALERTE\n{derniere['diagnostic'] or 'diagnostic en cours'}")
    else:
        st.success("### ✅ NORMAL\nAucune anomalie détectée")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("RMS", f"{derniere['rms']:.3f} g")
    c2.metric("Kurtosis", f"{derniere['kurtosis']:.1f}")
    c3.metric("Facteur de crête", f"{derniere['facteur_crete']:.1f}")
    c4.metric("Dernière mesure", str(derniere["horodatage"])[11:])

    # ---------- 2) Évolution des indicateurs ----------
    g1, g2 = st.columns(2)
    g1.altair_chart(courbe_avec_seuils(mesures, "rms", "RMS (énergie de la vibration)", "g",
                                       SEUILS["rms"]), width="stretch")
    g2.altair_chart(courbe_avec_seuils(mesures, "kurtosis", "Kurtosis (présence de chocs)", "",
                                       SEUILS["kurtosis"]), width="stretch")

    # ---------- 3) Dernier spectre d'enveloppe ----------
    spectre = lire("SELECT * FROM dernier_spectre WHERE capteur = ?", (capteur,))
    if not spectre.empty:
        donnees = pd.DataFrame({"frequence": json.loads(spectre.iloc[0]["frequences"]),
                                "amplitude": json.loads(spectre.iloc[0]["amplitudes"])})
        courbe = alt.Chart(donnees).mark_line(color="#534AB7").encode(
            x=alt.X("frequence:Q", title="Fréquence (Hz)", scale=alt.Scale(domain=[0, 400])),
            y=alt.Y("amplitude:Q", title="Amplitude"))
        reperes = alt.Chart(pd.DataFrame([{"frequence": f, "defaut": NOMS[nom]}
                                          for nom, f in SIGNATURES.items()])).mark_rule(
            strokeDash=[5, 4]).encode(
            x="frequence:Q",
            color=alt.Color("defaut:N", legend=alt.Legend(title="Fréquences signatures"),
                            scale=alt.Scale(domain=list(NOMS.values()),
                                            range=["#1D9E75", "#EF9F27", "#E24B4A"])))
        st.altair_chart((courbe + reperes).properties(
            title=f"Spectre d'enveloppe (0,5 s de signal, {spectre.iloc[0]['horodatage']})",
            height=280), width="stretch")

    # ---------- 4) Journal des alertes ----------
    st.subheader("Journal des alertes")
    journal = lire("SELECT horodatage, type, message FROM evenements WHERE capteur = ? "
                   "ORDER BY id DESC LIMIT 20", (capteur,))
    if journal.empty:
        st.write("Aucune alerte enregistrée.")
    else:
        st.dataframe(journal, width="stretch", hide_index=True)


tableau_de_bord()