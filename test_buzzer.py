from gpiozero import PWMOutputDevice
from time import sleep

# PIN CONFIGURATION
# GPIO 17 = Pin Fisico 11
PIN_BUZZER = 17

# Usiamo PWMOutputDevice per avere controllo totale su Frequenza e Duty Cycle
buzzer = PWMOutputDevice(PIN_BUZZER)

print("--- INIZIO TEST BUZZER / OSCILLOSCOPIO ---")

try:
    # --- TEST 1: 1000 Hz (1 kHz) ---
    print("1. Generazione: 1000 Hz (Duty Cycle 50%)")
    print("   -> Sull'oscilloscopio devi vedere un periodo di 1ms")
    
    buzzer.frequency = 1000  # 1 kHz esatti
    buzzer.value = 0.5       # 50% (Onda quadra perfetta per il suono)
    sleep(5)                 # Suona per 5 secondi

    # --- TEST 2: 2000 Hz (2 kHz) ---
    print("2. Generazione: 2000 Hz")
    print("   -> Sull'oscilloscopio devi vedere un periodo di 500us")
    
    buzzer.frequency = 2000
    buzzer.value = 0.5
    sleep(5)

    # --- TEST 3: 500 Hz (0.5 kHz) ---
    print("3. Generazione: 500 Hz")
    print("   -> Sull'oscilloscopio devi vedere un periodo di 2ms")
    
    buzzer.frequency = 500
    buzzer.value = 0.5
    sleep(5)

except KeyboardInterrupt:
    print("\nInterrotto dall'utente")

finally:
    print("Test Finito. Spengo il pin.")
    buzzer.off()
    buzzer.close()
