#include <Wire.h>

#define SLAVE_ADDR 0x40

void setup() {
  // Configura il LED per debug
  pinMode(13, OUTPUT);
  
  // Inizializza I2C come Slave
  Wire.begin(SLAVE_ADDR);
  Wire.onRequest(requestEvent);
  
  Serial.begin(115200);
}

void loop() {
  // Lampeggio LENTO per dire "Sono vivo e aspetto la Hub"
  digitalWrite(13, HIGH);
  delay(500);
  digitalWrite(13, LOW);
  delay(500);
  
  // Se sei collegato via USB, stampa questo
  // Serial.println("ECG Alive"); 
}

// Quando la Hub ci chiama, rispondiamo subito
void requestEvent() {
  // Rispondiamo con 2 byte: 100 (valore ECG finto) e 70 (Battito finto)
  Wire.write(100);
  Wire.write(70);
}