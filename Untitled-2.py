# ============================================================
# SYSTÈME DE CONTRÔLE DES LEDs - VERSION SIMULATION CONSOLE
# ============================================================
# Ce script remplace les appels matériels RPi.GPIO par une
# simulation visuelle dans le terminal. Il suffit de taper un
# code-barres au clavier (comme si c'était un scanner USB)
# et le système affiche l'état des LEDs dans la console.
# ============================================================

import mysql.connector   # Connexion à la base de données MySQL
import logging           # Journalisation des événements (logs)
import time              # Gestion des délais (blink, pause)
import sys               # Accès à stdin pour lire le scanner
import select            # Lecture non-bloquante de stdin


# ============================================================
# CONFIGURATION
# ============================================================

# Paramètres de connexion à la base de données MySQL.
# Modifiez ces valeurs selon votre environnement.
DB_CONFIG = {
    'host': 'localhost',
    'user': 'cablage_user',
    'password': 'VotreMotDePasse123!',
    'database': 'cablage_system'
}

# Configuration du système de logs :
# - level=INFO  → affiche les messages informatifs et les erreurs
# - format      → chaque ligne commence par la date/heure
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(message)s'
)


# ============================================================
# SIMULATION GPIO (REMPLACEMENT DE RPi.GPIO)
# ============================================================
# Sur un vrai Raspberry Pi, on importe RPi.GPIO pour piloter
# les broches électroniques. Ici, on crée une classe Python
# qui imite exactement la même interface (mêmes noms de méthodes,
# mêmes constantes) mais qui affiche l'état dans le terminal
# au lieu d'envoyer du courant dans les câbles.
# ============================================================

class SimulatedGPIO:
    """
    Simulation visuelle de RPi.GPIO dans le terminal.

    Toutes les méthodes ont le même nom et les mêmes paramètres
    que la vraie bibliothèque RPi.GPIO, ce qui permet de basculer
    entre simulation et matériel réel juste en changeant l'import.

    Fonctionnement :
    - Chaque broche (pin) a un état : HIGH (allumé) ou LOW (éteint).
    - L'état est stocké dans un dictionnaire de classe (_pin_states).
    - À chaque changement d'état, _render() affiche une barre visuelle
      avec des emojis 🟡 (allumé) et ⚫ (éteint).
    """

    # --- Constantes identiques à RPi.GPIO ---
    BCM = "BCM"   # Mode de numérotation des broches (Broadcom)
    OUT = "OUT"   # Direction : broche utilisée en sortie (pour allumer une LED)
    HIGH = 1      # Tension haute → LED allumée
    LOW = 0       # Tension basse → LED éteinte

    # Dictionnaire de classe partagé entre toutes les instances.
    # Clé = numéro de broche (pin), Valeur = état actuel (HIGH ou LOW).
    _pin_states: dict = {}

    @classmethod
    def setmode(cls, mode):
        """
        Définit le mode de numérotation des broches.
        En vrai GPIO : configure le matériel.
        En simulation : affiche juste un message informatif.
        """
        print(f"[GPIO SIM] Mode de numérotation : {mode}")

    @classmethod
    def setwarnings(cls, flag):
        """
        Active ou désactive les avertissements GPIO.
        En simulation : ignoré (aucun avertissement matériel possible).
        """
        pass  # Rien à faire en simulation

    @classmethod
    def setup(cls, pin, direction):
        """
        Initialise une broche en entrée ou en sortie.
        En vrai GPIO : configure le registre matériel de la broche.
        En simulation : enregistre la broche dans _pin_states à l'état LOW (éteint).

        Args:
            pin       : numéro de la broche GPIO (ex: 17)
            direction : GPIO.OUT pour une LED (on envoie un signal)
        """
        cls._pin_states[pin] = cls.LOW  # Par défaut, la LED est éteinte
        print(f"[GPIO SIM] Broche {pin} configurée en mode {direction}")

    @classmethod
    def output(cls, pin, state):
        """
        Change l'état d'une broche : allume ou éteint la LED.
        En vrai GPIO : envoie 3.3V (HIGH) ou 0V (LOW) sur la broche.
        En simulation : met à jour _pin_states et redessine l'affichage.

        Args:
            pin   : numéro de la broche GPIO
            state : GPIO.HIGH (1) pour allumer, GPIO.LOW (0) pour éteindre
        """
        cls._pin_states[pin] = state  # Mise à jour de l'état interne
        cls._render()                 # Rafraîchissement de l'affichage console

    @classmethod
    def cleanup(cls):
        """
        Remet toutes les broches à leur état par défaut et libère les ressources.
        En vrai GPIO : très important pour ne pas laisser des broches sous tension.
        En simulation : vide le dictionnaire et affiche un message de fin.
        """
        cls._pin_states.clear()
        print("\n[GPIO SIM] Nettoyage GPIO terminé — toutes les broches libérées.")

    @classmethod
    def _render(cls):
        """
        Affiche l'état actuel de toutes les broches sous forme visuelle.
        Cette méthode est appelée automatiquement à chaque appel à output().

        Exemple d'affichage :
            LEDs → 🟡 P4 | ⚫ P17 | 🟡 P27 | ⚫ P22 | ⚫ P23
        🟡 = LED allumée (HIGH), ⚫ = LED éteinte (LOW)
        """
        if not cls._pin_states:
            return  # Rien à afficher si aucune broche n'est configurée

        parts = []
        for pin, state in sorted(cls._pin_states.items()):
            # On choisit l'emoji selon l'état de la broche
            bulb = "🟡" if state == cls.HIGH else "⚫"
            parts.append(f"{bulb} P{pin}")

        # Affichage sur une seule ligne, broches séparées par |
        print(f"  LEDs → {' | '.join(parts)}")


# On crée une instance unique de la simulation.
# Dans tout le reste du code, on écrit GPIO.xxx() exactement
# comme on le ferait avec RPi.GPIO — aucun autre changement nécessaire.
GPIO = SimulatedGPIO()


# ============================================================
# CONNEXION BASE DE DONNÉES
# ============================================================

def connect_to_db():
    """
    Établit une connexion à la base de données MySQL.

    En cas d'échec (mauvais mot de passe, serveur inaccessible, etc.),
    le programme s'arrête immédiatement avec un message d'erreur clair.

    Retourne : un objet connexion MySQL actif.
    """
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        logging.info("✅ Connexion à MySQL réussie")
        return conn
    except Exception as e:
        logging.error(f"❌ Erreur de connexion MySQL: {e}")
        sys.exit(1)  # Arrêt du programme (code de sortie 1 = erreur)


def get_led_config(conn, barcode):
    """
    Recherche un code-barres dans la base de données et retourne
    la configuration des LEDs associée à ce produit.

    Étapes :
    1. Cherche la référence produit correspondant au code-barres.
    2. Si trouvée, récupère la liste des LEDs et leur état (allumé/éteint).

    Args:
        conn    : connexion MySQL active
        barcode : chaîne de caractères du code-barres scanné

    Retourne :
        (reference, leds) si le code-barres est trouvé
        (None, None)      si le code-barres est inconnu
    """
    # cursor(dictionary=True) → les résultats sont des dicts Python
    # au lieu de tuples, ce qui rend le code plus lisible (ex: row['nom_produit'])
    cursor = conn.cursor(dictionary=True)

    # Étape 1 : trouver la référence produit par son code-barres
    cursor.execute("""
        SELECT r.id, r.nom_produit, r.code_binaire
        FROM references r
        WHERE r.code_barre = %s
    """, (barcode,))
    reference = cursor.fetchone()  # Récupère la première (et unique) ligne

    # Si aucun produit ne correspond à ce code-barres, on retourne None
    if not reference:
        return None, None

    # Étape 2 : récupérer la configuration des LEDs pour ce produit
    # Chaque LED a une position (1, 2, 3...), un état (0 ou 1) et un numéro de broche
    cursor.execute("""
        SELECT position_led, etat, pin_gpio
        FROM leds_configuration
        WHERE reference_id = %s
        ORDER BY position_led
    """, (reference['id'],))
    leds = cursor.fetchall()  # Récupère toutes les lignes (une par LED)

    cursor.close()  # Libère le curseur pour éviter les fuites mémoire
    return reference, leds


# ============================================================
# GESTION DES LEDs
# ============================================================

def setup_gpio(leds):
    """
    Initialise les broches GPIO de toutes les LEDs en mode sortie
    et les éteint toutes au départ (état initial propre).

    Args:
        leds : liste de dicts contenant 'pin_gpio', 'etat', 'position_led'
    """
    GPIO.setmode(GPIO.BCM)       # Mode de numérotation Broadcom
    GPIO.setwarnings(False)      # Désactive les avertissements

    for led in leds:
        GPIO.setup(led['pin_gpio'], GPIO.OUT)        # Configure la broche en sortie
        GPIO.output(led['pin_gpio'], GPIO.LOW)       # Éteint la LED au démarrage


def turn_off_all_leds(leds):
    """
    Éteint toutes les LEDs de la liste.
    Utile pour remettre à zéro l'affichage avant d'allumer un nouveau pattern.

    Args:
        leds : liste de dicts contenant 'pin_gpio'
    """
    for led in leds:
        GPIO.output(led['pin_gpio'], GPIO.LOW)
    logging.info("💡 Toutes les LEDs sont éteintes")


def turn_on_leds(leds):
    """
    Allume ou éteint chaque LED selon son état défini dans la base de données.
    - etat = 1 → LED allumée (GPIO.HIGH)
    - etat = 0 → LED éteinte (GPIO.LOW)

    Les LEDs sont traitées dans l'ordre de leur position (position_led)
    pour garantir un affichage cohérent du pattern binaire.

    Args:
        leds : liste de dicts contenant 'pin_gpio', 'etat', 'position_led'

    Retourne :
        pattern (str) : chaîne binaire ex. "10110" représentant l'état des LEDs
    """
    pattern = ""

    # Tri par position pour construire le pattern dans le bon ordre
    for led in sorted(leds, key=lambda x: x['position_led']):
        pin = led['pin_gpio']
        state = led['etat']

        if state == 1:
            GPIO.output(pin, GPIO.HIGH)  # Allumer la LED
        else:
            GPIO.output(pin, GPIO.LOW)   # Éteindre la LED

        pattern += str(state)  # Ajoute "1" ou "0" au pattern binaire

    logging.info(f"🔢 Pattern des LEDs: {pattern}")
    return pattern


def blink_confirmation(leds, times=3):
    """
    Fait clignoter toutes les LEDs plusieurs fois pour signaler
    visuellement qu'un scan a été détecté avec succès.

    En simulation : affiche chaque phase ON/OFF dans le terminal
    avec un délai de 150ms entre chaque transition.

    Args:
        leds  : liste de dicts contenant 'pin_gpio'
        times : nombre de clignotements (défaut: 3)
    """
    print("[GPIO SIM] ✨ Clignotement de confirmation :")
    for i in range(times):
        # --- Phase allumée ---
        print(f"  Blink {i+1}/{times} — ALLUMÉ")
        for led in leds:
            GPIO.output(led['pin_gpio'], GPIO.HIGH)
        time.sleep(0.15)  # Pause 150ms LED allumée

        # --- Phase éteinte ---
        print(f"  Blink {i+1}/{times} — ÉTEINT")
        for led in leds:
            GPIO.output(led['pin_gpio'], GPIO.LOW)
        time.sleep(0.15)  # Pause 150ms LED éteinte


def blink_error(error_pins, times=5):
    """
    Clignote rapidement toutes les LEDs pour signaler une erreur
    (code-barres inconnu ou non trouvé dans la base de données).

    Le clignotement d'erreur est plus rapide (100ms) que la confirmation
    pour le distinguer visuellement.

    Args:
        error_pins : liste de numéros de broches à faire clignoter
        times      : nombre de clignotements rapides (défaut: 5)
    """
    print("[GPIO SIM] ❌ Clignotement d'erreur :")
    for i in range(times):
        # --- Phase allumée ---
        print(f"  Erreur blink {i+1}/{times} — ALLUMÉ")
        for pin in error_pins:
            GPIO.output(pin, GPIO.HIGH)
        time.sleep(0.1)  # Pause 100ms (plus rapide = signal d'alerte)

        # --- Phase éteinte ---
        print(f"  Erreur blink {i+1}/{times} — ÉTEINT")
        for pin in error_pins:
            GPIO.output(pin, GPIO.LOW)
        time.sleep(0.1)


# ============================================================
# SYSTÈME PRINCIPAL
# ============================================================

class LEDSystem:
    """
    Classe principale qui orchestre tout le système :
    - Connexion à la base de données
    - Initialisation des broches GPIO (simulées)
    - Boucle de lecture des codes-barres
    - Traitement et affichage des LEDs
    - Arrêt propre du système
    """

    def __init__(self):
        """
        Constructeur : initialise la connexion DB et les broches GPIO.
        Cette méthode est appelée une seule fois au démarrage.
        """
        # Connexion à MySQL (le programme s'arrête si la connexion échoue)
        self.conn = connect_to_db()

        # Liste des broches GPIO utilisées pour les LEDs.
        # Ces numéros correspondent aux broches BCM du Raspberry Pi.
        # En simulation, ils servent juste d'identifiants visuels.
        self.led_pins = [4, 17, 27, 22, 23]

        # Initialisation de toutes les broches en mode sortie, état éteint
        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)
        for pin in self.led_pins:
            GPIO.setup(pin, GPIO.OUT)       # Mode sortie
            GPIO.output(pin, GPIO.LOW)      # Éteint au départ

        logging.info("🔧 Système initialisé - Prêt à scanner des codes-barres")

    def process_scan(self, barcode):
        """
        Traite un code-barres reçu depuis le scanner (ou le clavier en simulation).

        Déroulement :
        1. Recherche du code-barres dans la base de données.
        2. Si introuvable → clignotement d'erreur.
        3. Si trouvé → clignotement de confirmation puis allumage du pattern.

        Args:
            barcode : chaîne de caractères du code-barres scanné
        """
        logging.info(f"\n{'='*40}")
        logging.info(f"📷 SCAN REÇU : {barcode}")
        logging.info(f"{'='*40}")

        # Interrogation de la base de données
        reference, leds = get_led_config(self.conn, barcode)

        # --- Cas 1 : code-barres inconnu ---
        if not reference or not leds:
            logging.warning(f"❌ Référence inconnue pour le code : {barcode}")
            # Signal d'erreur visuel : 5 clignotements rapides
            blink_error(self.led_pins, times=5)
            return  # On s'arrête ici, rien d'autre à faire

        # --- Cas 2 : référence trouvée ---
        logging.info(f"📦 Produit    : {reference['nom_produit']}")
        logging.info(f"🔢 Code bin.  : {reference['code_binaire']}")

        # Signal de confirmation visuel : 2 clignotements lents
        blink_confirmation(leds, times=2)

        # Petite pause avant d'afficher le pattern final
        time.sleep(0.2)

        # Allumage définitif des LEDs selon le pattern de la DB
        pattern = turn_on_leds(leds)
        logging.info(f"💡 LEDs allumées - Pattern : {pattern}")
        logging.info(f"{'='*40}\n")

    def run(self):
        """
        Boucle principale du programme.

        Fonctionnement :
        - Lit stdin caractère par caractère de façon non-bloquante (select).
        - Accumule les caractères dans un buffer.
        - Quand un retour à la ligne '\n' est reçu (fin de scan ou touche Entrée),
          le buffer est envoyé à process_scan() pour traitement.
        - La boucle tourne jusqu'à CTRL+C (KeyboardInterrupt).

        Note : select.select() avec un timeout de 0.05s permet de ne pas
        bloquer le programme en attendant une entrée. Cela simule exactement
        le comportement d'un scanner USB HID qui envoie les caractères
        très rapidement suivis d'un '\n'.
        """
        logging.info("\n" + "="*40)
        logging.info("🚀 SYSTÈME DÉMARRÉ (mode simulation console)")
        logging.info("="*40)
        logging.info("👉 Tapez un code-barres et appuyez sur ENTRÉE pour simuler un scan")
        logging.info("👉 Appuyez sur CTRL+C pour arrêter le programme\n")

        buffer = ""  # Accumulateur de caractères pour reconstituer le code-barres

        try:
            while True:
                # select() vérifie si stdin a des données à lire,
                # avec un timeout de 50ms pour ne pas bloquer indéfiniment.
                # [0] = liste des descripteurs prêts en lecture
                if select.select([sys.stdin], [], [], 0.05)[0]:
                    char = sys.stdin.read(1)  # Lit un seul caractère

                    if char == '\n':
                        # Fin du code-barres (ENTER reçu)
                        if buffer:
                            self.process_scan(buffer.strip())  # Traitement du scan
                            buffer = ""  # Remise à zéro du buffer pour le prochain scan
                    else:
                        # Caractère normal : on l'ajoute au buffer
                        buffer += char

        except KeyboardInterrupt:
            # L'utilisateur a appuyé sur CTRL+C → sortie propre
            logging.info("\n⚠ Arrêt demandé par l'utilisateur (CTRL+C)")

        finally:
            # Ce bloc s'exécute toujours, même en cas d'erreur inattendue
            self.shutdown()

    def shutdown(self):
        """
        Arrêt propre du système.

        Étapes :
        1. Éteindre toutes les LEDs (important sur vrai matériel pour éviter
           de laisser des broches sous tension).
        2. Libérer les ressources GPIO (cleanup).
        3. Fermer la connexion à la base de données.
        """
        logging.info("🛑 Arrêt du système en cours...")

        # Éteindre toutes les LEDs avant de couper
        for pin in self.led_pins:
            GPIO.output(pin, GPIO.LOW)

        # Libérer les ressources GPIO (en simulation : vide le dictionnaire)
        GPIO.cleanup()

        # Fermer proprement la connexion MySQL
        self.conn.close()

        logging.info("✅ Système arrêté proprement")


# ============================================================
# POINT D'ENTRÉE DU PROGRAMME
# ============================================================
# Ce bloc n'est exécuté que si on lance ce fichier directement
# (python led_system_sim.py), et non si on l'importe depuis un autre module.

if __name__ == "__main__":
    system = LEDSystem()  # Initialisation du système
    system.run()          # Démarrage de la boucle principale