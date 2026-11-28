"""
La passerelle LoRaWAN virtuelle (couche 2).

Une vraie passerelle reçoit les ondes radio et les transmet au serveur par
Internet avec le protocole "Semtech UDP Packet Forwarder" (port 1700).
Ici, on saute la partie radio : on reçoit directement les trames du nœud
virtuel et on les envoie à ChirpStack avec exactement le même protocole.

Messages du protocole (1er octet = version 2, puis un jeton, puis le type) :
  PUSH_DATA (0) -> passerelle vers serveur : trames reçues ou statistiques
  PULL_DATA (2) -> passerelle vers serveur : "je suis là", toutes les 10 s
  PULL_RESP (3) -> serveur vers passerelle : une trame à émettre (ex. Join Accept)
  TX_ACK    (5) -> passerelle vers serveur : "trame bien reçue"

Test seul (ChirpStack doit tourner) :
    python couche1/passerelle_udp.py
"""
import base64
import json
import os
import queue
import random
import socket
import threading
import time
from datetime import datetime, timezone

PUSH_DATA, PUSH_ACK, PULL_DATA, PULL_RESP, PULL_ACK, TX_ACK = range(6)
VERSION = 2

# 3 canaux par défaut de la région EU868 (MHz)
CANAUX_EU868 = [868.1, 868.3, 868.5]

# Position affichée sur la carte de ChirpStack (ENICarthage)
LATITUDE, LONGITUDE, ALTITUDE = 36.8475, 10.2737, 20


class PasserelleVirtuelle:
    def __init__(self, gateway_id: str, serveur: str = "127.0.0.1", port: int = 1700):
        self.eui = bytes.fromhex(gateway_id)
        self.adresse_serveur = (serveur, port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("0.0.0.0", 0))     # port local choisi automatiquement
        self.sock.settimeout(1.0)
        self.descendants = queue.Queue()   # trames reçues du serveur (Join Accept...)
        self.nb_recus = 0
        self.nb_acks = 0
        self._actif = True
        threading.Thread(target=self._ecouter, daemon=True).start()
        threading.Thread(target=self._maintenir, daemon=True).start()
        print(f"[passerelle] {gateway_id} -> serveur {serveur}:{port} (UDP)")

    # ---------- envoi ----------
    def _entete(self, type_msg: int) -> bytes:
        return bytes([VERSION]) + os.urandom(2) + bytes([type_msg]) + self.eui

    def _push(self, contenu: dict) -> None:
        paquet = self._entete(PUSH_DATA) + json.dumps(contenu).encode()
        self.sock.sendto(paquet, self.adresse_serveur)

    def envoyer_trame(self, phy_payload: bytes) -> None:
        """Transmet une trame LoRaWAN 'reçue par radio' au serveur."""
        canal = random.randrange(len(CANAUX_EU868))
        self.nb_recus += 1
        self._push({"rxpk": [{
            "tmst": int(time.monotonic() * 1_000_000) & 0xFFFFFFFF,
            "chan": canal,
            "rfch": 0,
            "freq": CANAUX_EU868[canal],
            "stat": 1,                  # CRC correct
            "modu": "LORA",
            "datr": "SF7BW125",         # DR5 : jusqu'à 222 octets de données
            "codr": "4/5",
            "rssi": random.randint(-80, -60),
            "lsnr": round(random.uniform(7.0, 10.0), 1),
            "size": len(phy_payload),
            "data": base64.b64encode(phy_payload).decode(),
        }]})

    def _envoyer_stats(self) -> None:
        self._push({"stat": {
            "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S GMT"),
            "lati": LATITUDE, "long": LONGITUDE, "alti": ALTITUDE,
            "rxnb": self.nb_recus, "rxok": self.nb_recus, "rxfw": self.nb_recus,
            "ackr": 100.0, "dwnb": 0, "txnb": 0,
        }})

    # ---------- tâches de fond ----------
    def _maintenir(self) -> None:
        """PULL_DATA toutes les 10 s (pour recevoir les réponses) et stats toutes les 30 s."""
        dernier_stat = 0.0
        while self._actif:
            self.sock.sendto(self._entete(PULL_DATA), self.adresse_serveur)
            if time.time() - dernier_stat >= 30:
                self._envoyer_stats()
                dernier_stat = time.time()
            time.sleep(10)

    def _ecouter(self) -> None:
        while self._actif:
            try:
                paquet, _ = self.sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:              # serveur injoignable ou socket fermé
                time.sleep(0.5)
                continue
            if len(paquet) < 4:
                continue
            type_msg = paquet[3]
            if type_msg in (PUSH_ACK, PULL_ACK):
                self.nb_acks += 1
            elif type_msg == PULL_RESP:
                txpk = json.loads(paquet[4:])["txpk"]
                self.descendants.put(base64.b64decode(txpk["data"]))
                # on confirme au serveur que la trame a été "émise"
                ack = bytes([VERSION]) + paquet[1:3] + bytes([TX_ACK]) + self.eui
                self.sock.sendto(ack, self.adresse_serveur)

    # ---------- utilitaires ----------
    def attendre_descendant(self, timeout: float) -> bytes:
        return self.descendants.get(timeout=timeout)

    def arreter(self) -> None:
        self._actif = False
        time.sleep(1.1)
        self.sock.close()


if __name__ == "__main__":
    from pathlib import Path

    cfg = json.loads((Path(__file__).resolve().parent / "config_lorawan.json").read_text(encoding="utf-8"))
    gw = PasserelleVirtuelle(cfg["gateway_id"], cfg["serveur"], cfg["port"])
    print("[passerelle] En marche pendant 40 s ... regardez ChirpStack > Gateways")
    for s in range(40, 0, -10):
        time.sleep(10)
        etat = "connectée (OK)" if gw.nb_acks else "pas de réponse du serveur (ERREUR)"
        print(f"[passerelle] {etat} (accusés reçus : {gw.nb_acks}) - encore {s - 10} s")
    gw.arreter()