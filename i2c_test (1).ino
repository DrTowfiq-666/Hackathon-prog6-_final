#include <Wire.h>
#include "wiring_private.h"

// --- ADDRESS CONFIGURATION ---
#define HUB_ADDR      0x08
#define ADDR_ECG      0x40
#define ADDR_GENERIC  0x68   // Address for the simulation triggers (Accel/RTC)

// --- PIN DEFINITIONS (Bit-Banging) ---
// Side A (Left) -> Maps to: SpO2 + Temperature
#define PIN_A_SCL 39
#define PIN_A_SDA 28

// Side B (Right) -> Maps to: NIBP + Respiration
#define PIN_B_SCL 13
#define PIN_B_SDA 11

// --- HARDWARE WIRE FOR RASPBERRY PI ---
#define W0_SCL 27
#define W0_SDA 26
TwoWire WireBackbone(&sercom5, W0_SDA, W0_SCL);

// Data Buffer to send to Raspberry Pi
// [0] = ECG Waveform
// [1] = Heart Rate
// [2] = Status Side A (1 = SpO2 + Temp Connected)
// [3] = Status Side B (1 = NIBP + Resp Connected)
volatile uint8_t data_buffer[4] = {0, 0, 0, 0};

// Internal State
int ecg_side = 0; // 0=Lost, 1=SideA, 2=SideB

void setup() {
  Serial.begin(115200);
  // while(!Serial) delay(10); // Uncomment for debugging

  Serial.println("\n--- HUB SIMULATION MASTER (Multi-Param) ---");

  // 1. Setup Backbone (Slave for Raspberry Pi)
  WireBackbone.begin(HUB_ADDR);
  WireBackbone.onRequest(requestEvent);
  pinPeripheral(W0_SDA, PIO_SERCOM_ALT);
  pinPeripheral(W0_SCL, PIO_SERCOM_ALT);
  NVIC_EnableIRQ(SERCOM5_IRQn);
  
  // 2. Setup Sensor Pins (Software I2C / Bit-Banging)
  pinMode(PIN_A_SDA, INPUT_PULLUP);
  pinMode(PIN_A_SCL, INPUT_PULLUP);
  pinMode(PIN_B_SDA, INPUT_PULLUP);
  pinMode(PIN_B_SCL, INPUT_PULLUP);
  
  Serial.println("System Ready. Scanning sensors...");
}

void loop() {
  // --- 1. ECG MANAGEMENT (0x40) ---
  // If lost, scan both sides
  if (ecg_side == 0) {
    if (softProbe(PIN_A_SDA, PIN_A_SCL, ADDR_ECG)) ecg_side = 1;
    else if (softProbe(PIN_B_SDA, PIN_B_SCL, ADDR_ECG)) ecg_side = 2;
  }
  
  // Read ECG Data
  if (ecg_side > 0) {
    uint8_t val1 = 0, val2 = 0;
    bool success = false;
    
    if (ecg_side == 1) success = softRead2Bytes(PIN_A_SDA, PIN_A_SCL, ADDR_ECG, &val1, &val2);
    else success = softRead2Bytes(PIN_B_SDA, PIN_B_SCL, ADDR_ECG, &val1, &val2);

    if (success) {
      data_buffer[0] = val1; // Wave
      data_buffer[1] = val2; // HR
    } else {
      ecg_side = 0; // Lost sensor
      data_buffer[0] = 255; 
    }
  } else {
    data_buffer[0] = 255; // Flag for "LEAD OFF"
  }

  // --- 2. SIDE A STATUS (SpO2 + Temp) ---
  // Check for generic sensor (0x68) on Side A
  if (softProbe(PIN_A_SDA, PIN_A_SCL, ADDR_GENERIC)) {
    data_buffer[2] = 1; // Connected
  } else {
    data_buffer[2] = 0; // Disconnected
  }

  // --- 3. SIDE B STATUS (NIBP + Resp) ---
  // Check for generic sensor (0x68) on Side B
  if (softProbe(PIN_B_SDA, PIN_B_SCL, ADDR_GENERIC)) {
    data_buffer[3] = 1; // Connected
  } else {
    data_buffer[3] = 0; // Disconnected
  }

  delay(20); // 50Hz Refresh Rate
}

// --- RASPBERRY PI INTERFACE ---
void requestEvent() {
  WireBackbone.write((uint8_t*)data_buffer, 4);
}

void SERCOM5_Handler() { WireBackbone.onService(); }

// ================================================================
// SOFTWARE I2C FUNCTIONS (Bit-Banging) - NO FREEZE GUARANTEE
// ================================================================
void i2c_start(int sda, int scl) {
  pinMode(sda, OUTPUT); digitalWrite(sda, LOW); delayMicroseconds(5);
  pinMode(scl, OUTPUT); digitalWrite(scl, LOW); delayMicroseconds(5);
}
void i2c_stop(int sda, int scl) {
  pinMode(sda, OUTPUT); digitalWrite(sda, LOW); delayMicroseconds(5);
  pinMode(scl, INPUT); delayMicroseconds(5); pinMode(sda, INPUT); delayMicroseconds(5);
}
bool i2c_write(int sda, int scl, uint8_t data) {
  for (int i = 0; i < 8; i++) {
    if (data & 0x80) pinMode(sda, INPUT);
    else { pinMode(sda, OUTPUT); digitalWrite(sda, LOW); }
    data <<= 1; delayMicroseconds(5); pinMode(scl, INPUT); delayMicroseconds(5);
    pinMode(scl, OUTPUT); digitalWrite(scl, LOW); delayMicroseconds(5);
  }
  pinMode(sda, INPUT); delayMicroseconds(5); pinMode(scl, INPUT); delayMicroseconds(5);
  bool ack = digitalRead(sda) == LOW;
  pinMode(scl, OUTPUT); digitalWrite(scl, LOW); return ack;
}
uint8_t i2c_read(int sda, int scl, bool send_ack) {
  uint8_t data = 0; pinMode(sda, INPUT);
  for (int i = 0; i < 8; i++) {
    data <<= 1; delayMicroseconds(5); pinMode(scl, INPUT); delayMicroseconds(5);
    if (digitalRead(sda)) data |= 1;
    pinMode(scl, OUTPUT); digitalWrite(scl, LOW);
  }
  if (send_ack) { pinMode(sda, OUTPUT); digitalWrite(sda, LOW); } else { pinMode(sda, INPUT); }
  delayMicroseconds(5); pinMode(scl, INPUT); delayMicroseconds(5);
  pinMode(scl, OUTPUT); digitalWrite(scl, LOW); pinMode(sda, INPUT); return data;
}
bool softProbe(int sda, int scl, uint8_t addr) {
  i2c_start(sda, scl);
  bool found = i2c_write(sda, scl, (addr << 1)); 
  i2c_stop(sda, scl);
  return found;
}
bool softRead2Bytes(int sda, int scl, uint8_t addr, uint8_t *b1, uint8_t *b2) {
  i2c_start(sda, scl);
  if (!i2c_write(sda, scl, (addr << 1) | 1)) { i2c_stop(sda, scl); return false; }
  *b1 = i2c_read(sda, scl, true); *b2 = i2c_read(sda, scl, false);
  i2c_stop(sda, scl); return true;
}