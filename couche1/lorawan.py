"""
Le nœud LoRaWAN virtuel (LoRaWAN 1.0.x, activation OTAA, chiffrement AES-128).

Ce fichier fabrique les trames exactement comme un vrai capteur LoRaWAN :
  1. Join Request  : "Bonjour, je suis tel capteur" (signé avec l'AppKey)
  2. Join Accept   : réponse du serveur -> on en déduit 2 clés de session
  3. Uplinks       : nos données, chiffrées (AppSKey) et signées (NwkSKey)

Test seul (ChirpStack doit tourner) :
    python couche1/lorawan.py
"""
import json
import os
import struct
from pathlib import Path

from Crypto.Cipher import AES
from Crypto.Hash import CMAC


def aes_chiffrer(cle: bytes, bloc: bytes) -> bytes:
    """Chiffrement AES-128 d'un bloc de 16 octets (mode ECB)."""
    return AES.new(cle, AES.MODE_ECB).encrypt(bloc)


def calculer_mic(cle: bytes, donnees: bytes) -> bytes:
    """MIC = les 4 premiers octets d'un AES-CMAC : la 'signature' de la trame."""
    cmac = CMAC.new(cle, ciphermod=AES)
    cmac.update(donnees)
    return cmac.digest()[:4]


class NoeudLoRaWAN:
    def __init__(self, dev_eui: str, join_eui: str, app_key: str):
        # Les identifiants s'écrivent "à l'endroit" dans ChirpStack,
        # mais voyagent "à l'envers" (little-endian) dans les trames radio.
        self.dev_eui = bytes.fromhex(dev_eui)
        self.join_eui = bytes.fromhex(join_eui)
        self.app_key = bytes.fromhex(app_key)

        self.dev_nonce = b""    # nombre aléatoire choisi à chaque Join Request
        self.dev_addr = None    # adresse courte donnée par le serveur (4 octets)
        self.nwk_s_key = None   # clé de session réseau  -> signature (MIC)
        self.app_s_key = None   # clé de session application -> chiffrement des données
        self.fcnt_up = 0        # compteur de trames montantes

    @property
    def est_active(self) -> bool:
        return self.dev_addr is not None

    # ---------- 1) Join Request ----------
    def trame_join_request(self) -> bytes:
        self.dev_nonce = os.urandom(2)
        mhdr = b"\x00"  # type de message : Join Request
        corps = mhdr + self.join_eui[::-1] + self.dev_eui[::-1] + self.dev_nonce
        return corps + calculer_mic(self.app_key, corps)

    # ---------- 2) Join Accept ----------
    def traiter_join_accept(self, trame: bytes) -> None:
        mhdr = trame[:1]
        if mhdr[0] >> 5 != 1:
            raise ValueError("Ce n'est pas un Join Accept")

        # Particularité LoRaWAN : le serveur a "déchiffré" le Join Accept,
        # donc le capteur le "chiffre" pour le lire.
        clair = AES.new(self.app_key, AES.MODE_ECB).encrypt(trame[1:])
        contenu, mic = clair[:-4], clair[-4:]
        if calculer_mic(self.app_key, mhdr + contenu) != mic:
            raise ValueError("MIC du Join Accept invalide : l'AppKey est-elle la bonne ?")

        app_nonce, net_id, dev_addr = contenu[0:3], contenu[3:6], contenu[6:10]

        # Les 2 côtés calculent les MÊMES clés de session, sans jamais les envoyer.
        base = app_nonce + net_id + self.dev_nonce + b"\x00" * 7
        self.nwk_s_key = aes_chiffrer(self.app_key, b"\x01" + base)
        self.app_s_key = aes_chiffrer(self.app_key, b"\x02" + base)
        self.dev_addr = dev_addr[::-1]
        self.fcnt_up = 0

    # ---------- 3) Uplink (nos données) ----------
    def trame_uplink(self, donnees: bytes, fport: int = 1) -> bytes:
        if not self.est_active:
            raise RuntimeError("Le nœud doit d'abord faire un Join (OTAA)")

        addr = self.dev_addr[::-1]
        fcnt = self.fcnt_up
        fhdr = addr + b"\x00" + struct.pack("<H", fcnt & 0xFFFF)  # DevAddr, FCtrl, FCnt
        msg = b"\x40" + fhdr + bytes([fport]) + self._chiffrer(donnees, fcnt)

        # Bloc B0 + message -> MIC avec la NwkSKey
        b0 = (b"\x49" + b"\x00" * 4 + b"\x00" + addr + struct.pack("<I", fcnt)
              + b"\x00" + bytes([len(msg)]))
        self.fcnt_up += 1
        return msg + calculer_mic(self.nwk_s_key, b0 + msg)

    def _chiffrer(self, donnees: bytes, fcnt: int) -> bytes:
        """Chiffrement des données avec l'AppSKey (AES en mode compteur, comme la spec)."""
        addr = self.dev_addr[::-1]
        resultat = bytearray()
        for i in range(0, len(donnees), 16):
            bloc_a = (b"\x01" + b"\x00" * 4 + b"\x00" + addr + struct.pack("<I", fcnt)
                      + b"\x00" + bytes([i // 16 + 1]))
            flux = aes_chiffrer(self.app_s_key, bloc_a)
            resultat += bytes(x ^ y for x, y in zip(donnees[i:i + 16], flux))
        return bytes(resultat)


def charger_config() -> dict:
    chemin = Path(__file__).resolve().parent / "config_lorawan.json"
    return json.loads(chemin.read_text(encoding="utf-8"))


# ---------- Test : Join + un message "hello" ----------
if __name__ == "__main__":
    import queue
    import time

    from passerelle_udp import PasserelleVirtuelle

    cfg = charger_config()
    passerelle = PasserelleVirtuelle(cfg["gateway_id"], cfg["serveur"], cfg["port"])
    noeud = NoeudLoRaWAN(cfg["dev_eui"], cfg["join_eui"], cfg["app_key"])
    time.sleep(1)  # laisse la passerelle se présenter au serveur (PULL_DATA)

    for essai in range(1, 4):
        print(f"[nœud] Envoi du Join Request (essai {essai}) ...")
        passerelle.envoyer_trame(noeud.trame_join_request())
        try:
            reponse = passerelle.attendre_descendant(timeout=10)
        except queue.Empty:
            print("[nœud] Pas de réponse, on réessaie.")
            continue
        noeud.traiter_join_accept(reponse)
        print(f"[nœud] Join Accept reçu ! DevAddr = {noeud.dev_addr.hex()}")
        print(f"[nœud] NwkSKey = {noeud.nwk_s_key.hex()}")
        print(f"[nœud] AppSKey = {noeud.app_s_key.hex()}")
        break
    else:
        raise SystemExit("[nœud] Échec du Join : vérifiez ChirpStack et config_lorawan.json")

    time.sleep(2)
    trame = noeud.trame_uplink(b"hello")
    passerelle.envoyer_trame(trame)
    print(f"[nœud] Uplink 'hello' envoyé ({len(trame)} octets) : {trame.hex(' ')}")
    time.sleep(2)
    passerelle.arreter()