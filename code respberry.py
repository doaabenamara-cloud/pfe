# import RPi.GPIO as GPIO

##import RPi.GPIO as GPIO works on raspberry
import mysql.connector
import logging
import time
import sys
import select

# ============================================================
# CONFIGURATION
# ============================================================

# Configuration de la connexion MySQL
DB_CONFIG = {
    'host': 'localhost',
    'user': 'cablage_user',
    'password': 'VotreMotDePasse123!',
    'database': 'cablage_system'
}

# Configuration du logging pour tracer les événements
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(message)s'
)

# ============================================================
# CONNEXION BASE DE DONNÉES
# ============================================================

def connect_to_db():
    """Établit une connexion à la base de données MySQL."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        logging.info("✅ Connexion à MySQL réussie")
        return conn
    except Exception as e:
        logging.error(f" Erreur de connexion MySQL: {e}")
        sys.exit(1)

def get_led_config(conn, barcode):
    """
    Recherche le code-barres dans la base de données.
    Retourne la référence et la configuration des LEDs, ou None si introuvable.
    """
    cursor = conn.cursor(dictionary=True)
    
    # Recherche de la référence par code-barres
    cursor.execute("""
        SELECT r.id, r.nom_produit, r.code_binaire
        FROM references r
        WHERE r.code_barre = %s
    """, (barcode,))
    
    reference = cursor.fetchone()
    
    if not reference:
        return None, None
    
    # Récupération de la configuration des LEDs pour cette référence
    cursor.execute("""
        SELECT position_led, etat, pin_gpio
        FROM leds_configuration
        WHERE reference_id = %s
        ORDER BY position_led
    """, (reference['id'],))
    
    leds = cursor.fetchall()
    cursor.close()
    
    return reference, leds

# ============================================================
# GESTION DES LEDs
# ============================================================

def setup_gpio(leds):
    """Configure les pins GPIO des LEDs comme sorties et les éteint initialement."""
    GPIO.setmode(GPIO.BCM)
    GPIO.setwarnings(False)
    
    for led in leds:
        GPIO.setup(led['pin_gpio'], GPIO.OUT)
        GPIO.output(led['pin_gpio'], GPIO.LOW)  # Éteindre toutes les LEDs au départ

def turn_off_all_leds(leds):
    """Éteint toutes les LEDs spécifiées."""
    for led in leds:
        GPIO.output(led['pin_gpio'], GPIO.LOW)
    logging.info("💡 Toutes les LEDs sont éteintes")

def turn_on_leds(leds):
    """
    Allume les LEDs selon leur état dans la base de données.
    etat=1 → Allumé, etat=0 → Éteint.
    Retourne le pattern binaire affiché.
    """
    pattern = ""
    
    for led in sorted(leds, key=lambda x: x['position_led']):
        pin = led['pin_gpio']
        state = led['etat']
        
        if state == 1:
            GPIO.output(pin, GPIO.HIGH)  # Allumer la LED
            pattern += "1"
        else:
            GPIO.output(pin, GPIO.LOW)   # Éteindre la LED
            pattern += "0"
    
    logging.info(f" Pattern des LEDs: {pattern}")
    return pattern

def blink_confirmation(leds, times=3):
    """
    Clignote toutes les LEDs pour confirmer visuellement le scan.
    """
    for _ in range(times):
        # Allumer toutes les LEDs
        for led in leds:
            GPIO.output(led['pin_gpio'], GPIO.HIGH)
        time.sleep(0.15)
        
        # Éteindre toutes les LEDs
        for led in leds:
            GPIO.output(led['pin_gpio'], GPIO.LOW)
        time.sleep(0.15)

def blink_error(error_pins, times=5):
    """
    Clignote rapidement les pins spécifiées pour signaler une erreur.
    """
    for _ in range(times):
        for pin in error_pins:
            GPIO.output(pin, GPIO.HIGH)
        time.sleep(0.1)
        for pin in error_pins:
            GPIO.output(pin, GPIO.LOW)
        time.sleep(0.1)

# ============================================================
# LECTEUR CODE-BARRES (Scanner USB simulé via stdin)
# ============================================================

def read_barcode():
    """
    Lit un code-barres depuis stdin (le scanner USB envoie le code suivi d'ENTER).
    Retourne le code ou None si aucun caractère n'est lu dans le délai.
    """
    buffer = ""
    
    # Vérifie s'il y a une entrée disponible dans les 0.1 seconde
    if select.select([sys.stdin], [], [], 0.1)[0]:
        char = sys.stdin.read(1)
        
        if char == '\n':
            # Code complet reçu
            if buffer:
                return buffer.strip()
        else:
            buffer += char
    
    return None

# ============================================================
# SYSTÈME PRINCIPAL
# ============================================================

class LEDSystem:
    
    def __init__(self):
        # Connexion à la base de données
        self.conn = connect_to_db()
        
        # Liste des pins GPIO pour les LEDs (utilisés pour les erreurs)
        self.led_pins = [4, 17, 27, 22, 23]  # Pins ajustés pour cet exemple
        
        # Initialisation des GPIO
        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)
        
        for pin in self.led_pins:
            GPIO.setup(pin, GPIO.OUT)
            GPIO.output(pin, GPIO.LOW)
        
        logging.info(" Système initialisé - Prêt à scanner des codes-barres")
    
    def process_scan(self, barcode):
        """
        Traite un code-barres scanné :
        1. Recherche dans la DB.
        2. Allume les LEDs selon la configuration.
        """
        logging.info(f"\n{'='*40}")
        logging.info(f" SCAN: {barcode}")
        logging.info(f"{'='*40}")
        
        # Recherche dans la base de données
        reference, leds = get_led_config(self.conn, barcode)
        
        if not reference or not leds:
            # Référence inconnue
            logging.warning(f"❌ Référence inconnue: {barcode}")
            blink_error(self.led_pins, times=5)
            return
        
        # Référence trouvée
        logging.info(f" Référence: {reference['nom_produit']}")
        logging.info(f"   Code binaire: {reference['code_binaire']}")
        
        # Clignotement de confirmation
        blink_confirmation(leds, times=2)
        time.sleep(0.2)
        
        # Allumage des LEDs selon le pattern
        pattern = turn_on_leds(leds)
        
        logging.info(f"💡 LEDs allumées: {pattern}")
        logging.info(f"{'='*40}\n")
    
    def run(self):
        """Boucle principale du système."""
        logging.info("\n" + "="*40)
        logging.info("🚀 SYSTÈME DÉMARRÉ")
        logging.info("="*40)
        logging.info("Scannez un code-barres pour contrôler les LEDs")
        logging.info("Appuyez sur CTRL+C pour arrêter\n")
        
        buffer = ""
        
        try:
            while True:
                # Lecture caractère par caractère depuis stdin
                if select.select([sys.stdin], [], [], 0.05)[0]:
                    char = sys.stdin.read(1)
                    
                    if char == '\n':
                        # Code complet - traitement
                        if buffer:
                            self.process_scan(buffer.strip())
                            buffer = ""
                    else:
                        buffer += char
        
        except KeyboardInterrupt:
            logging.info("\n⚠ Arrêt demandé par l'utilisateur")
        
        finally:
            self.shutdown()
    
    def shutdown(self):
        """Nettoyage à l'arrêt du système."""
        logging.info("🛑 Arrêt du système")
        
        # Éteindre toutes les LEDs
        for pin in self.led_pins:
            GPIO.output(pin, GPIO.LOW)
        
        GPIO.cleanup()
        self.conn.close()
        logging.info("✅ Système arrêté proprement")

# ============================================================
# LANCEMENT
# ============================================================

if __name__ == "__main__":
    system = LEDSystem()
    system.run()