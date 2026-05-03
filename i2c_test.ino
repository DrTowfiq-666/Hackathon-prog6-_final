#include <Wire.h>
#include "wiring_private.h"

// --- CONFIGURAZIONE ---
#define HUB_ADDR 0x08       // Indirizzo per il Raspberry
#define SENSOR_ADDR 0x40    // Indirizzo dell'ECG

// Pin BACKBONE (Verso Raspberry - Usiamo Hardware Wire qui che funziona bene)
#define W0_SCL 27
#define W0_SDA 26
TwoWire WireBackbone(&sercom5, W0_SDA, W0_SCL);

// Pin SENSORI (Verso ECG - Usiamo Software I2C qui per evitare blocchi)
// Side A
#define PIN_A_SCL 39
#define PIN_A_SDA 28
// Side B
#define PIN_B_SCL 13
#define PIN_B_SDA 11

volatile uint8_t ecg_val = 0;
volatile uint8_t hr_val = 0;
int active_side = 0; // 0=Nessuno, 1=Lato A, 2=Lato B

void setup() {
  Serial.begin(115200);
  while(!Serial) delay(10); // Aspetta seriale
  
  Serial.println("\n--- HUB SOFTWARE I2C MODE ---");

  // 1. Inizializza Backbone (Hardware) per il Raspberry
  WireBackbone.begin(HUB_ADDR);
  WireBackbone.onRequest(requestEvent);
  pinPeripheral(W0_SDA, PIO_SERCOM_ALT);
  pinPeripheral(W0_SCL, PIO_SERCOM_ALT);
  Serial.println("Backbone OK.");

  // 2. Inizializza i pin dei sensori come INPUT (stato di riposo I2C)
  pinMode(PIN_A_SDA, INPUT_PULLUP);
  pinMode(PIN_A_SCL, INPUT_PULLUP);
  pinMode(PIN_B_SDA, INPUT_PULLUP);
  pinMode(PIN_B_SCL, INPUT_PULLUP);
  
  // FORZIAMO GLI HANDLER BACKBONE (Importante!)
  NVIC_EnableIRQ(SERCOM5_IRQn);
  
  Serial.println("Starting Scan (Safe Mode)...");
}

void loop() {
  // Scansione periodica se perso
  if (active_side == 0) {
    if (softProbe(PIN_A_SDA, PIN_A_SCL)) {
      Serial.println(">>> TROVATO SU LATO B!");
      active_side = 1;
    } 
    else if (softProbe(PIN_B_SDA, PIN_B_SCL)) {
      Serial.println(">>> TROVATO SU LATO A!");
      active_side = 2;
    }
    else {
      Serial.println("Nessun sensore. Riprovo...");
      delay(1000);
    }
  } 
  else {
    // Lettura continua
    bool success = false;
    if (active_side == 1) success = softRead(PIN_A_SDA, PIN_A_SCL);
    else success = softRead(PIN_B_SDA, PIN_B_SCL);
    
    if (!success) {
      Serial.println("Sensore perso!");
      active_side = 0;
    }
    delay(20); 
  }
}

// --- FUNZIONI SOFTWARE I2C (BIT-BANG) ---
// Queste funzioni pilotano i pin manualmente. NON SI POSSONO BLOCCARE.

void i2c_start(int sda, int scl) {
  pinMode(sda, OUTPUT); digitalWrite(sda, LOW);
  delayMicroseconds(5);
  pinMode(scl, OUTPUT); digitalWrite(scl, LOW);
}

void i2c_stop(int sda, int scl) {
  pinMode(sda, OUTPUT); digitalWrite(sda, LOW);
  pinMode(scl, INPUT); // Release SCL
  delayMicroseconds(5);
  pinMode(sda, INPUT); // Release SDA
  delayMicroseconds(5);
}

bool i2c_write(int sda, int scl, uint8_t data) {
  for (int i = 0; i < 8; i++) {
    digitalWrite(sda, (data & 0x80) ? HIGH : LOW);
    pinMode(sda, (data & 0x80) ? INPUT : OUTPUT); // Open drain emulation
    data <<= 1;
    delayMicroseconds(5);
    pinMode(scl, INPUT); // Clock High
    delayMicroseconds(5);
    pinMode(scl, OUTPUT); digitalWrite(scl, LOW); // Clock Low
  }
  // ACK Check
  pinMode(sda, INPUT);
  pinMode(scl, INPUT);
  delayMicroseconds(5);
  bool ack = digitalRead(sda) == LOW;
  pinMode(scl, OUTPUT); digitalWrite(scl, LOW);
  return ack;
}

uint8_t i2c_read(int sda, int scl, bool send_ack) {
  uint8_t data = 0;
  pinMode(sda, INPUT);
  for (int i = 0; i < 8; i++) {
    data <<= 1;
    pinMode(scl, INPUT); // High
    delayMicroseconds(5);
    if (digitalRead(sda)) data |= 1;
    pinMode(scl, OUTPUT); digitalWrite(scl, LOW); // Low
  }
  // Send ACK/NACK
  pinMode(sda, OUTPUT); digitalWrite(sda, send_ack ? LOW : HIGH);
  delayMicroseconds(5);
  pinMode(scl, INPUT); // High
  delayMicroseconds(5);
  pinMode(scl, OUTPUT); digitalWrite(scl, LOW); // Low
  pinMode(sda, INPUT); // Release SDA
  return data;
}

// Cerca il sensore
bool softProbe(int sda, int scl) {
  i2c_start(sda, scl);
  bool found = i2c_write(sda, scl, (SENSOR_ADDR << 1)); // Write address
  i2c_stop(sda, scl);
  return found;
}

// Leggi i dati
bool softRead(int sda, int scl) {
  i2c_start(sda, scl);
  if (!i2c_write(sda, scl, (SENSOR_ADDR << 1) | 1)) { // Read mode
    i2c_stop(sda, scl);
    return false;
  }
  ecg_val = i2c_read(sda, scl, true);  // Ack first byte
  hr_val = i2c_read(sda, scl, false);  // Nack last byte
  i2c_stop(sda, scl);
  
  // Debug
  // Serial.print("ECG: "); Serial.println(ecg_val);
  return true;
}

// Handler per Raspberry (Hardware)
void requestEvent() {
  WireBackbone.write(ecg_val);
  WireBackbone.write(hr_val);
}
void SERCOM5_Handler() { WireBackbone.onService(); }