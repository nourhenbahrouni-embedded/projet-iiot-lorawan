import argparse
import queue
import time

from scipy.io import loadmat
from scipy.signal import resample_poly

from payload import ECHANTILLONS_PAR_BLOC, decoder_bloc, encoder_bloc

# Les 4 scénarios : nom -> (fichier, fréquence d'origine)
SCENARIOS = {
    "sain":      ("data/97.mat",  48000),
    "bague_int": ("data/105.mat", 12000),
    "bille":     ("data/118.mat", 12000),
    "bague_ext": ("data/130.mat", 12000),
}
FS = 12000  # tous les signaux sont ramenés à 12 000 mesures par seconde


def charger_signal(scenario):
    chemin, fs_origine = SCENARIOS[scenario]
    contenu = loadmat(chemin)
    # on prend la variable qui finit par "_DE_time" (le capteur côté moteur)
    variable = next(nom for nom in contenu if nom.endswith("_DE_time"))
    signal = contenu[variable].ravel()
    if fs_origine != FS:
        # le fichier sain est à 48 kHz : on garde 1 mesure sur 4 (avec filtrage)
        signal = resample_poly(signal, 1, fs_origine // FS)
    return signal


class EmetteurConsole:
    """Mode test : on affiche le message au lieu de l'envoyer."""

    def envoyer(self, payload):
        numero, valeurs = decoder_bloc(payload)
        print(f"[bloc {numero:4d}] {len(payload)} octets | "
              f"{payload[:7].hex(' ')} ... | vibration max : {abs(valeurs).max():.3f} g")

    def fermer(self):
        pass


class EmetteurLoRaWAN:
    """Mode réel : Join OTAA puis envoi chiffré via la passerelle virtuelle."""

    def __init__(self):
        from lorawan import NoeudLoRaWAN, charger_config
        from passerelle_udp import PasserelleVirtuelle

        cfg = charger_config()
        self.passerelle = PasserelleVirtuelle(cfg["gateway_id"], cfg["serveur"], cfg["port"])
        self.noeud = NoeudLoRaWAN(cfg["dev_eui"], cfg["join_eui"], cfg["app_key"])
        self._rejoindre()

    def _rejoindre(self, essais=3):
        time.sleep(1)  # laisse la passerelle se présenter au serveur (PULL_DATA)
        for essai in range(1, essais + 1):
            print(f"[nœud] Join Request (essai {essai}) ...")
            self.passerelle.envoyer_trame(self.noeud.trame_join_request())
            try:
                reponse = self.passerelle.attendre_descendant(timeout=10)
                self.noeud.traiter_join_accept(reponse)
                print(f"[nœud] Join Accept reçu : DevAddr = {self.noeud.dev_addr.hex()}\n")
                return
            except queue.Empty:
                print("[nœud] Pas de réponse, on réessaie.")
        raise SystemExit("Échec du Join : vérifiez que ChirpStack tourne et config_lorawan.json")

    def envoyer(self, payload):
        trame = self.noeud.trame_uplink(payload)
        self.passerelle.envoyer_trame(trame)
        numero, valeurs = decoder_bloc(payload)
        print(f"[bloc {numero:4d}] FCnt {self.noeud.fcnt_up - 1:5d} | trame chiffrée {len(trame)} octets | "
              f"vibration max : {abs(valeurs).max():.3f} g")
        # on ignore les éventuels messages descendants du serveur (commandes MAC)
        while not self.passerelle.descendants.empty():
            self.passerelle.descendants.get_nowait()

    def fermer(self):
        self.passerelle.arreter()


def main():
    parser = argparse.ArgumentParser(description="Capteur de vibrations virtuel")
    parser.add_argument("--scenario", choices=SCENARIOS, default="sain")
    parser.add_argument("--intervalle", type=float, default=2.0,
                        help="secondes entre deux messages")
    parser.add_argument("--max-blocs", type=int, default=0,
                        help="nombre de messages à envoyer (0 = tout le fichier)")
    parser.add_argument("--sortie", choices=["console", "lorawan"], default="console",
                        help="console = test à l'écran, lorawan = envoi réel vers ChirpStack")
    args = parser.parse_args()

    signal = charger_signal(args.scenario)
    nb_blocs = len(signal) // ECHANTILLONS_PAR_BLOC
    print(f"Scénario : {args.scenario} | {len(signal)} mesures "
          f"({len(signal) / FS:.1f} s) -> {nb_blocs} messages possibles")
    print(f"Sortie : {args.sortie} | Ctrl + C pour arrêter\n")

    emetteur = EmetteurLoRaWAN() if args.sortie == "lorawan" else EmetteurConsole()
    try:
        for i in range(nb_blocs):
            bloc = signal[i * ECHANTILLONS_PAR_BLOC:(i + 1) * ECHANTILLONS_PAR_BLOC]
            emetteur.envoyer(encoder_bloc(i, bloc))
            if args.max_blocs and i + 1 >= args.max_blocs:
                break
            time.sleep(args.intervalle)
    except KeyboardInterrupt:
        print("\nArrêt demandé.")
    finally:
        emetteur.fermer()


if __name__ == "__main__":
    main()