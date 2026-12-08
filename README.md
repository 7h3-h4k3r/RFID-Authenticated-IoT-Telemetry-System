# RFID-Authenticated IoT Telemetry System

An end-to-end, access-controlled environmental telemetry pipeline built on **Zephyr RTOS (RP2040)** and **Raspberry Pi**. Sensor telemetry is continuously sampled on the edge microcontroller, transmitted over UART to a Linux gateway, gated by **MFRC522 RFID hardware authentication**, and visualized in real time on a **Node-RED `uibuilder`** web dashboard over MQTT.

---

## 🎥 Demo & Media

* **LinkedIn Video Demo:** [Watch Project Walkthrough on LinkedIn](https://lnkd.in/p/eUb5Ar4e) *(Replace `#` with your LinkedIn post URL)*
---

## 🏗️ System Architecture

```text
[Sensors: MQ135, Soil Moisture, HW-038, LDR]
                     │ (ADC)
                     ▼
        ┌─────────────────────────┐
        │   Raspberry Pi Pico     │
        │     (RP2040 / Zephyr)   │
        └────────────┬────────────┘
                     │ UART (JSON Telemetry)
                     ▼
        ┌─────────────────────────┐       SPI        ┌────────────────┐
        │   Raspberry Pi Gateway  │◄────────────────►│ MFRC522 RFID   │
        │   (Python Edge Daemon)  │                  │    Reader      │
        └────────────┬────────────┘                  └────────────────┘
                     │ MQTT (Local Mosquitto Broker)
                     ▼
        ┌─────────────────────────┐
        │   Node-RED + uibuilder  │◄── Browser Reload Reset (`/iot/cmd`)
        │   (Real-Time Web UI)    │
        └─────────────────────────┘
```

---

## ✨ Key Features

* **RTOS-Driven Edge Sensing:** Multi-sensor data acquisition on Raspberry Pi Pico (RP2040) running **Zephyr RTOS**, formatting live ADC readings into structured JSON payloads over UART.
* **Hardware-Backed Session Gating:** The Raspberry Pi gateway blocks telemetry forwarding until a valid RFID card/tag is scanned via the **MFRC522** SPI reader.
* **Stateful Session Reset on Reload:** Integrated Node-RED `uibuilder` lifecycle events (`uibuilderCtrl: client connect`) to automatically publish a reset command over MQTT (`/iot/cmd`), resetting the Python gateway's authentication state whenever the browser reloads.
* **Custom Real-Time Dashboard:** Built with Node-RED `uibuilder` for low-latency WebSocket updates without heavy dashboard overhead.

---

## 🛠️ Tech Stack & Hardware

* **Microcontroller & RTOS:** Raspberry Pi Pico (RP2040), Zephyr RTOS (C, Devicetree, Kconfig)
* **Edge Gateway:** Raspberry Pi (Python, `pyserial`, `paho-mqtt`, `RPi.GPIO` / SPI)
* **Sensors & Peripherals:**
  * **MFRC522** (13.56 MHz RFID Reader via SPI)
  * **MQ135** (Air Quality Sensor)
  * **HW-038** (Water Level Depth Sensor)
  * **Soil Moisture Sensor**
  * **LDR** (Ambient Light Sensor)
* **Messaging & Visualization:** Eclipse Mosquitto (MQTT), Node-RED, `node-red-contrib-uibuilder` (HTML/CSS/JS)



---

## 🚀 Setup & Running

### 1. RP2040 Firmware (Zephyr RTOS)
```bash
git clone https://github.com/7h3-h4k3r/adcsensor-driver-zephyr.git
west build -b rpi_pico adcsensor-driver-zephyr/

```

### 2. Raspberry Pi Gateway
```bash
git clone https://github.com/7h3-h4k3r/RFID-Authenticated-IoT-Telemetry-System.git

cd RFID-Authenticated-IoT-Telemetry-System

python3 -m venv .app

source .app/bin/active

pip install -r requirements.txt

python3 app.py & python3 camera.py

```

### 3. Node-RED Flow
1. Open Node-RED 
2. Import `nodered-flows/flows.json` via **Menu → Import**.
3. Ensure `node-red-contrib-uibuilder` and Mosquitto MQTT broker (`localhost:1883`) are running, then click **Deploy**.

---

## 👤 Author

**Sridharanitharan B**  
Firmware & IoT Engineer  
[Portfolio](https://sridharanitharan.zeal.ninja) • [GitHub](https://github.com/7h3-h4k3r)