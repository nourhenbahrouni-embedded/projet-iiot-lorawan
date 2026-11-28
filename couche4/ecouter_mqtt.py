import base64
import json

import paho.mqtt.client as mqtt

# Adresse de Mosquitto (le broker MQTT lancé avec ChirpStack dans Docker)
BROKER = "localhost"
PORT = 1883

# L'identifiant de l'application "surveillance-vibrations" (voir notes.txt)
APPLICATION_ID = "38d957d2-e677-4b68-a06b-d14e1c806bd7"

# Le sujet auquel on s'abonne : les uplinks ("up") de tous les capteurs (+) de l'application
SUJET = f"application/{APPLICATION_ID}/device/+/event/up"


def quand_connecte(client, userdata, flags, reason_code, properties):
    print("Connecté à Mosquitto :", reason_code)
    client.subscribe(SUJET)
    print("Abonné au sujet :", SUJET)
    print("En attente de messages... (Ctrl + C pour arrêter)\n")


def quand_message(client, userdata, msg):
    evenement = json.loads(msg.payload)            # le message est un texte JSON
    octets = base64.b64decode(evenement["data"])   # nos 203 octets, déjà déchiffrés par ChirpStack
    signal = evenement["rxInfo"][0]
    print(f"Message reçu sur : {msg.topic}")
    print(f"  capteur : {evenement['deviceInfo']['deviceName']} | fCnt : {evenement['fCnt']}")
    print(f"  taille : {len(octets)} octets | RSSI : {signal['rssi']} dBm | SNR : {signal['snr']} dB")
    print(f"  début des données : {octets[:9].hex(' ')} ...\n")


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = quand_connecte
client.on_message = quand_message
client.connect(BROKER, PORT)

try:
    client.loop_forever()      # boucle infinie : attend et traite les messages
except KeyboardInterrupt:
    print("Arrêt demandé.")
    client.disconnect()