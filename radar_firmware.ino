// ============================================================
//  RADAR FIRMWARE — ELEGOO UNO R3 + HC-SR04 + SG90 SERVO
//  Sweeps 0→180→0 degrees, fires the ultrasonic sensor at
//  each step, and streams "ANGLE,DISTANCE_CM\n" over serial.
// ============================================================

#include <Servo.h>

// ── Pin Assignments ──────────────────────────────────────────
//  NOTE: The Servo library on UNO hijacks Timer1, which controls
//  PWM on pins 9 & 10. Sensor pins are moved to 7 & 8 to avoid
//  conflicts with the original wiring.
const int SERVO_PIN = 6;   // Servo signal wire (orange/yellow)
const int TRIG_PIN  = 7;   // HC-SR04 Trig
const int ECHO_PIN  = 8;   // HC-SR04 Echo

// ── Radar Parameters ─────────────────────────────────────────
const int MAX_RANGE_CM  = 200;  // Readings beyond this are clamped
const int SWEEP_STEP_MS = 50;   // Milliseconds between angle steps
                                 // Lower = faster sweep, less stable

Servo radarServo;

int currentAngle = 0;
int sweepDir     = 1;   // +1 sweeping right, -1 sweeping left


// ── Setup ────────────────────────────────────────────────────
void setup() {
  Serial.begin(9600);

  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);

  radarServo.attach(SERVO_PIN);
  radarServo.write(0);    // Park at 0° on startup
  delay(600);             // Let servo reach start position
}


// ── Ultrasonic Measurement ────────────────────────────────────
// Sends a 10µs trigger pulse and times the returning echo.
// Returns distance in cm, clamped to MAX_RANGE_CM.
// pulseIn timeout = 30 000 µs ≈ 510 cm max raw range.
int measureDistance() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  long duration = pulseIn(ECHO_PIN, HIGH, 30000UL);
  int  dist     = (int)(duration * 0.034 / 2.0);

  // 0 means timeout (nothing detected); treat as max range
  if (dist == 0 || dist > MAX_RANGE_CM) {
    dist = MAX_RANGE_CM;
  }
  return dist;
}


// ── Main Loop ─────────────────────────────────────────────────
// Each iteration:
//   1. Measure distance at the current angle
//   2. Transmit "ANGLE,DISTANCE" over serial
//   3. Advance the angle and reverse direction at the limits
void loop() {
  int distance = measureDistance();

  // Protocol: "90,45\n"  (angle degrees, distance cm)
  Serial.print(currentAngle);
  Serial.print(",");
  Serial.println(distance);

  // Advance sweep angle
  currentAngle += sweepDir;

  if (currentAngle >= 180) {
    currentAngle = 180;
    sweepDir = -1;
  } else if (currentAngle <= 0) {
    currentAngle = 0;
    sweepDir = 1;
  }

  radarServo.write(currentAngle);
  delay(SWEEP_STEP_MS);
}
