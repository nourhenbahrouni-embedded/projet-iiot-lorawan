# Surveillance vibratoire de roulements par LoRaWAN (simulation I-IoT)

Projet tutoré GSI-3 · ENICarthage · 2026-2027
Réalisé par : **Nourhen Bahrouni** · Encadrant : *à compléter*

Chaîne IoT industrielle complète, **100 % simulée sur un seul PC**, qui détecte automatiquement l'usure d'un roulement de machine à partir de ses vibrations, puis identifie la pièce abîmée.

```
Dataset CWRU → capteur virtuel → LoRaWAN (OTAA, AES-128) → passerelle → ChirpStack → MQTT
            → analyse Python (RMS, Kurtosis, FFT d'enveloppe, règles d'alerte) → SQLite → tableau de bord
```

---

## 1. Architecture

```mermaid
flowchart LR
    A[Fichiers CWRU .mat] --> B[node_simulator.py<br/>capteur virtuel]
    B --> C[lorawan.py<br/>OTAA + AES-128]
    C --> D[passerelle_udp.py<br/>Semtech UDP]
    D -- UDP 1700 --> E[ChirpStack<br/>Docker]
    E -- MQTT 1883 --> F[analyse.py<br/>indicateurs, règles, FFT]
    F --> G[(SQLite<br/>donnees_iiot.db)]
    G --> H[dashboard.py<br/>Streamlit :8501]
```

| Couche | Rôle | Réalisation |
|---|---|---|
| 1. Capteur | mesurer et émettre | `couche1/node_simulator.py`, `payload.py`, `lorawan.py` |
| 2. Passerelle | relayer vers le serveur | `couche1/passerelle_udp.py` (protocole Semtech UDP) |
| 3. Réseau IoT | vérifier, déchiffrer, distribuer | ChirpStack v4 + Mosquitto (Docker Compose) |
| 4. Analyse | calculer et décider | `couche4/analyse.py`, `regles.py`, `diagnostic.py`, `base_donnees.py` |
| 5. Supervision | afficher et alerter | `couche5/dashboard.py` (Streamlit) |

## 2. Structure du dépôt

```
├── couche1/
│   ├── node_simulator.py           capteur virtuel (programme principal de la couche 1)
│   ├── payload.py                  encodage / décodage des messages (203 octets)
│   ├── lorawan.py                  nœud LoRaWAN : Join OTAA, chiffrement AES, MIC
│   ├── passerelle_udp.py           passerelle virtuelle (Semtech UDP Packet Forwarder)
│   ├── config_lorawan.example.json modèle de configuration (à copier, voir § 4.5)
│   ├── lire_donnees.py             exploration : contenu d'un fichier CWRU
│   └── tracer_signaux.py           exploration : signal sain / abîmé
├── couche4/
│   ├── analyse.py                  abonnement MQTT, fenêtres, indicateurs, décision
│   ├── regles.py                   moteur de règles (hystérésis + confirmation)
│   ├── diagnostic.py               spectre d'enveloppe et identification du défaut
│   ├── base_donnees.py             enregistrement SQLite
│   ├── explorer_fft.py             exploration : spectres FFT des 4 scénarios
│   ├── ecouter_mqtt.py             outil : afficher les messages MQTT bruts
│   └── lire_base.py                outil : afficher le contenu de la base
├── couche5/
│   └── dashboard.py                tableau de bord temps réel
├── requirements.txt
├── comparaison_sain_abime.png
└── spectres_fft.png
```

## 3. Prérequis

- Windows 10/11 (testé), Linux ou macOS
- Python 3.10 ou plus récent (testé avec Python 3.14)
- Git
- Docker Desktop (avec WSL 2 sous Windows)

## 4. Installation

Toutes les commandes se lancent depuis la racine du projet (exemples en PowerShell).

### 4.1 Récupérer le projet et installer les bibliothèques

```powershell
git clone https://github.com/nourhenbahrouni-embedded/projet-iiot-lorawan.git
cd projet-iiot-lorawan
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4.2 Télécharger les données CWRU

Les fichiers ne sont pas inclus dans le dépôt. Source : [CWRU Bearing Data Center](https://engineering.case.edu/bearingdatacenter) (moteur à 0 HP, défauts de 0,007 pouce).

| Scénario | Fichier | Fréquence d'origine |
|---|---|---|
| `sain` | `97.mat` | 48 kHz (ramené à 12 kHz par le code) |
| `bague_int` | `105.mat` | 12 kHz |
| `bille` | `118.mat` | 12 kHz |
| `bague_ext` | `130.mat` | 12 kHz |

```powershell
mkdir data
$ProgressPreference = 'SilentlyContinue'
foreach ($n in 97,105,118,130) { Invoke-WebRequest -UseBasicParsing -Uri "https://engineering.case.edu/sites/default/files/$n.mat" -OutFile "data\$n.mat" }
```

### 4.3 Lancer ChirpStack (Docker)

```powershell
git clone https://github.com/chirpstack/chirpstack-docker.git chirpstack
cd chirpstack
docker compose up -d
cd ..
```

Interface web : <http://localhost:8080> (identifiants par défaut `admin` / `admin`). La région EU868 est configurée par défaut.

### 4.4 Configurer ChirpStack (une seule fois)

Dans l'interface web, partie **Tenant** :

1. **Gateways → Add gateway** : nom `passerelle-virtuelle`, Gateway ID `1122334455667788`.
2. **Device profiles → Add** : région `EU868`, MAC `LoRaWAN 1.0.3`, révision `A`, onglet *Join* : **Device supports OTAA** activé.
3. **Applications → Add** : nom `surveillance-vibrations`. Noter l'**application id** affiché.
4. Dans l'application, **Add device** : DevEUI `0a00000000000001`, Join EUI `0000000000000000`, profil ci-dessus. Onglet **OTAA keys** : générer l'**Application key**.

> Astuce : désactiver la traduction automatique du navigateur sur `localhost:8080`, elle perturbe les formulaires de ChirpStack.

### 4.5 Configurer le projet

1. Copier le modèle de configuration, puis y coller votre Application key :
   ```powershell
   Copy-Item couche1\config_lorawan.example.json couche1\config_lorawan.json
   ```
2. Dans `couche4/analyse.py` (et `couche4/ecouter_mqtt.py`), remplacer `APPLICATION_ID` par l'application id noté à l'étape 4.4.

> `config_lorawan.json` contient une clé secrète : il est exclu du dépôt par le `.gitignore`.

## 5. Utilisation

Docker Desktop doit être lancé et ChirpStack démarré (§ 4.3). Ouvrir 3 terminaux, environnement `.venv` activé dans chacun :

| Terminal | Commande | Rôle |
|---|---|---|
| 1 | `python couche4/analyse.py` | analyse en temps réel + enregistrement |
| 2 | `streamlit run couche5/dashboard.py` | tableau de bord sur <http://localhost:8501> |
| 3 | `python couche1/node_simulator.py --scenario bague_int --sortie lorawan --intervalle 0.3 --max-blocs 72` | capteur virtuel |

Options du capteur virtuel :

| Option | Valeurs | Défaut |
|---|---|---|
| `--scenario` | `sain`, `bague_int`, `bille`, `bague_ext` | `sain` |
| `--sortie` | `console` (test à l'écran), `lorawan` (envoi réel) | `console` |
| `--intervalle` | secondes entre deux messages | `2` |
| `--max-blocs` | nombre de messages (0 = tout le fichier) | `0` |

Scénario de démonstration : `sain` → `bague_int` → `sain` → `bague_ext` (72 blocs chacun).

Outils de test :

```powershell
python couche1/lorawan.py           # teste le Join OTAA et envoie "hello"
python couche1/passerelle_udp.py    # teste la connexion de la passerelle (40 s)
python couche4/explorer_fft.py      # trace les spectres des 4 scénarios
python couche4/lire_base.py         # affiche le contenu de la base
```

Pour repartir d'une base vide : arrêter `analyse.py`, puis `Remove-Item donnees_iiot.db*`.

## 6. Méthode d'analyse

**Message LoRaWAN (203 octets)** : type (1 octet) + numéro de bloc (2 octets) + 100 mesures en int16 (accélération en g × 1000). La limite en EU868 au débit DR5 est de 222 octets.

**Indicateurs**, calculés sur des fenêtres de 12 blocs (1 200 mesures = 0,1 s) : RMS, valeur crête, facteur de crête, Kurtosis.

**Moteur de règles**, avec hystérésis et confirmation sur 2 fenêtres consécutives :

| Indicateur | Seuil d'alerte | Seuil de retour |
|---|---|---|
| RMS | 0,10 g (≈ 1,4 × référence saine) | 0,09 g |
| Kurtosis | 4,0 | 3,5 |

**Identification du défaut** par spectre d'enveloppe (filtre 2–5 kHz, transformée de Hilbert, FFT) sur 0,5 s de signal (précision 2 Hz). Fréquences signatures du roulement SKF 6205 à 1797 tr/min : bague extérieure ≈ 107 Hz, bille ≈ 141 Hz, bague intérieure ≈ 162 Hz. Le type n'est annoncé que si le pic est net (score ≥ 10 et ≥ 2 × le suivant).

## 7. Résultats

| Scénario | RMS (g) | Kurtosis | Décision | Diagnostic FFT |
|---|---|---|---|---|
| Sain | 0,070 – 0,074 | 2,6 – 3,0 | NORMAL | – |
| Bague intérieure | 0,28 – 0,29 | 5,2 – 5,9 | ALERTE | bague intérieure, 162 Hz (score ≈ 34) |
| Bague extérieure | 0,64 – 0,70 | 7,2 – 8,1 | ALERTE | bague extérieure, 107 Hz (score ≈ 61–67) |
| Bille | 0,12 – 0,14 | 2,4 – 3,3 | ALERTE (RMS) | indéterminé (aucun pic net) |

Les 4 scénarios sont correctement classés, sans fausse alerte sur le roulement sain.

## 8. Limites et perspectives

- Débit LoRaWAN : transmettre le signal brut impose de « ralentir le temps » (1 bloc de 8 ms toutes les 0,3 à 2 s). En réel, il faudrait calculer les indicateurs dans le capteur (edge computing) et n'envoyer que quelques octets.
- Les seuils sont calibrés sur les mêmes données que celles qui servent au test (risque de sur-ajustement). Une validation sur les autres charges moteur (1, 2, 3 HP) est à prévoir.
- Le défaut de bille n'est pas identifiable par spectre d'enveloppe sur ce jeu de données.
- Sécurité : identifiants ChirpStack par défaut et clés stockées dans un fichier local. À durcir en production.

## 9. Technologies

Python (NumPy, SciPy, pycryptodome, paho-mqtt, pandas, Altair, Streamlit), LoRaWAN 1.0.3 (OTAA, AES-128), ChirpStack v4, Mosquitto (MQTT), Docker Compose, SQLite.

Données : Case Western Reserve University Bearing Data Center.
