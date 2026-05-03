from __future__ import annotations
import logging
import random
import time
import math
import json
import paho.mqtt.client as mqtt
from provider_base import VitalSignsData, VitalSignsProvider

# --- GPIO SETUP (SAFE MODE) ---
try:
    from gpiozero import PWMOutputDevice
    HAS_GPIO = True
except ImportError:
    HAS_GPIO = False
    print("⚠️ GPIOZERO LIBRARY MISSING: Audio disabled.")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("I2CProvider")

# --- CONFIGURATION ---
MQTT_BROKER = "localhost"
MQTT_PORT = 1883
TOPIC_CONTROL = "lifeliners/control/#"
TOPIC_STATUS = "lifeliners/status"
BUZZER_PIN = 17 

class I2CProvider(VitalSignsProvider):
    def __init__(self, bus: int = 1):
        self.bus_num = bus
        self._bus = None
        self.ADDR_HUB = 0x08 
        
        # --- AUDIO STATE ---
        self.buzzer = None
        self.audio_state = "SILENT"
        self.last_beep_hr = 0
        
        if HAS_GPIO:
            try:
                # Start silent (freq 1000, value 0)
                self.buzzer = PWMOutputDevice(BUZZER_PIN, frequency=1000, initial_value=0)
                logger.info(f"✅ Buzzer initialized on GPIO {BUZZER_PIN}")
            except Exception as e:
                logger.error(f"❌ GPIO Init Error: {e}")
        
        # --- SIMULATION VARS ---
        self.current_hr = 70
        self.current_spo2 = 98.0
        self.current_resp = 16
        self.sys_bp = 120
        self.dia_bp = 80
        self.current_temp = 36.8
        
        # --- OVERRIDES ---
        self.override_hr = None
        self.override_spo2 = None
        self.override_resp = None
        
        # --- TIMING ---
        self.last_update_hr = 0
        self.last_update_spo2 = 0
        self.last_update_resp = 0
        self.last_update_temp = 0
        self.last_update_nibp = 0
        self.last_mqtt_publish = 0
        self.resp_phase = 0.0
        
        self._init_bus()
        
        # --- MQTT ---
        self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        try:
            self.client.connect(MQTT_BROKER, MQTT_PORT, 60)
            self.client.loop_start()
            logger.info("✅ MQTT Connected.")
        except Exception as e:
            logger.error(f"❌ MQTT Error: {e}")

    def on_connect(self, client, userdata, flags, rc):
        client.subscribe(TOPIC_CONTROL)

    def on_message(self, client, userdata, msg):
        topic = msg.topic
        payload = msg.payload.decode('utf-8')
        try:
            if "hr" in topic: self.override_hr = int(payload)
            elif "spo2" in topic: self.override_spo2 = float(payload)
            elif "resp" in topic: self.override_resp = int(payload)
            elif "reset" in topic:
                self.override_hr = None
                self.override_spo2 = None
                self.override_resp = None
                self.current_hr = 70
                self.current_spo2 = 98.0
                self.current_resp = 16
                self.sys_bp = 120
                self.dia_bp = 80
                self._update_buzzer_safe("SILENT")
                logger.info("RESET executed.")
        except ValueError:
            pass

    def _init_bus(self) -> None:
        try:
            from smbus2 import SMBus
            self._bus = SMBus(self.bus_num)
        except Exception as e:
            logger.error(f"❌ I2C Bus Error: {e}")
            self._bus = None

    def _update_buzzer_safe(self, new_state: str, hr: int = 0):
        """Wrapper sicuro per l'audio. Se fallisce, non blocca il programma."""
        try:
            if not self.buzzer: return

            # 1. FLATLINE (Morto) -> Tono continuo 2000Hz
            if new_state == "FLATLINE":
                if self.audio_state != "FLATLINE":
                    self.buzzer.off()
                    self.buzzer.frequency = 2000
                    self.buzzer.value = 0.5
                    self.audio_state = "FLATLINE"

            # 2. PULSE (Vivo) -> Beep sincronizzato
            elif new_state == "PULSE":
                # Protezione matematica: se HR è pazzo (<1), forzalo a 60 per non crashare
                safe_hr = hr if hr > 0 else 60
                
                # Aggiorna solo se HR cambia di molto (evita glitch audio)
                if self.audio_state != "PULSE" or abs(safe_hr - self.last_beep_hr) > 5:
                    self.buzzer.off()
                    self.buzzer.frequency = 1000 # 1000Hz standard
                    
                    # Calcolo matematico del ritmo
                    # Es: 60bpm = 1 secondo per battito.
                    # On: 0.1s, Off: 0.9s
                    seconds_per_beat = 60.0 / float(safe_hr)
                    on_time = 0.1
                    off_time = seconds_per_beat - on_time
                    
                    if off_time < 0.05: off_time = 0.05 # Limite fisico tachicardia

                    self.buzzer.blink(on_time=on_time, off_time=off_time, on_value=0.5, off_value=0, background=True)
                    
                    self.audio_state = "PULSE"
                    self.last_beep_hr = safe_hr

            # 3. SILENT
            else:
                if self.audio_state != "SILENT":
                    self.buzzer.off()
                    self.buzzer.value = 0
                    self.audio_state = "SILENT"
                    
        except Exception as e:
            # Se l'audio esplode, stampiamo l'errore ma NON blocchiamo il grafico
            print(f"⚠️ AUDIO ERROR: {e}")

    def read(self) -> VitalSignsData:
        data = VitalSignsData()
        
        # MQTT Status Update
        if time.time() - self.last_mqtt_publish > 0.5:
            self._publish_status()
            self.last_mqtt_publish = time.time()
        
        if not self._bus:
            # Riprova a connettere se perso
            self._init_bus()
            return data

        try:
            # --- I2C READING ---
            # Se questo fallisce, va in Exception e vediamo perché
            block = self._bus.read_i2c_block_data(self.ADDR_HUB, 0, 4)
            
            ecg_raw = block[0]
            status_side_a = block[2]
            status_side_b = block[3]
            
            # --- 1. ECG LOGIC ---
            if ecg_raw == 255:
                data.ecg_attached = False
                self._update_buzzer_safe("SILENT")
            else:
                data.ecg_attached = True
                
                # Calcolo HR
                if self.override_hr is not None:
                    self.current_hr = self.override_hr
                else:
                    if time.time() - self.last_update_hr > 1.0:
                        trend = 0
                        if self.current_hr > 80: trend = -1
                        elif self.current_hr < 60: trend = 1
                        change = random.randint(-2+trend, 2+trend)
                        self.current_hr += change
                        self.current_hr = max(50, min(160, self.current_hr))
                        self.last_update_hr = time.time()
                
                data.heart_rate = self.current_hr

                # --- AUDIO LOGIC ---
                if self.current_hr == 0:
                    self._update_buzzer_safe("FLATLINE")
                    data.ecg_samples = [0.0]
                else:
                    self._update_buzzer_safe("PULSE", hr=self.current_hr)
                    t = time.time() * 10
                    data.ecg_samples = [math.sin(t) + random.uniform(-0.1, 0.1)]

            # --- 2. SpO2 LOGIC ---
            if status_side_a == 1:
                data.spo2_attached = True
                data.temp_attached = True
                if self.override_spo2 is not None:
                    self.current_spo2 = self.override_spo2
                else:
                    if time.time() - self.last_update_spo2 > 2.0:
                        drift = random.choice([-0.1, 0, 0.1])
                        self.current_spo2 += drift
                        self.current_spo2 = max(90.0, min(100.0, self.current_spo2))
                        self.last_update_spo2 = time.time()
                data.spo2 = int(self.current_spo2)
                data.pulse = self.current_hr
                data.temperature_c = self.current_temp
                data.spo2_wave_samples = [(math.sin(time.time()*6)+1)/2]
            else:
                data.spo2_attached = False
                data.temp_attached = False

            # --- 3. RESP LOGIC ---
            if status_side_b == 1:
                data.nibp_attached = True
                data.resp_attached = True
                if self.override_resp is not None:
                    self.current_resp = self.override_resp
                else:
                    if time.time() - self.last_update_resp > 4.0:
                        target = random.randint(14, 18)
                        if self.current_resp < target: self.current_resp += 1
                        elif self.current_resp > target: self.current_resp -= 1
                        self.last_update_resp = time.time()
                data.resp_rate = self.current_resp
                if time.time() - self.last_update_nibp > 5.0:
                    self.sys_bp += random.randint(-1, 1)
                    self.sys_bp = max(115, min(125, self.sys_bp))
                    self.dia_bp = self.sys_bp - 40
                    self.last_update_nibp = time.time()
                data.nibp_text = f"{self.sys_bp}/{self.dia_bp}"
                self.resp_phase += 0.05
                data.resp_samples = [math.sin(self.resp_phase)]
            else:
                data.nibp_attached = False
                data.resp_attached = False

        except Exception as e:
            # ECCO IL FIX: Se c'è un errore, lo vediamo a schermo!
            print(f"🔥 CRASH LOOP: {e}")
            pass
        
        return data

    def _publish_status(self):
        try:
            payload = {
                "hr": self.current_hr,
                "spo2": int(self.current_spo2),
                "resp": self.current_resp,
                "bp": f"{self.sys_bp}/{self.dia_bp}",
                "temp": self.current_temp
            }
            self.client.publish(TOPIC_STATUS, json.dumps(payload))
        except:
            pass
