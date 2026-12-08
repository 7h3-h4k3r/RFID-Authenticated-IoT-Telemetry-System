from RPLCD.i2c import CharLCD
from gpiozero import Button
from mfrc522 import MFRC522
import subprocess
import os
import json
import threading
from time import sleep , monotonic
from dotenv import load_dotenv
import pigpio
from libs.Usensor import RepeatingTimer , read_and_print
from libs import client

load_dotenv()
IRQ_PIN = 4
DEBOUNCE_SEC = 0.05  
ComIEnReg = 0x02
ComIrqReg = 0x04
RX_PIN = 20     
BAUDRATE = 9600

TRIG_PIN = 17  
ECHO_PIN = 27  
INTERVAL = 5.0

rfid_active = threading.Event()
uart_active = threading.Event()

rfid_active.set()
uart_active.clear()

dist_timer = RepeatingTimer(INTERVAL, read_and_print)


class Node:
    
    def __init__(self,lcd,client,reader):
        self.lcd = lcd
        self.client = client
        self.broker = os.getenv("MQTT_BROKER")
        self.port = int(os.getenv("PORT"))
        self.reader = reader
        self.state_lock = threading.Lock()
        self.spi_lock = threading.Lock()
        self.lcd_lock = threading.Lock()
        self.shared_uid = None
        self.last_scan_time = 0
        self.pi = pigpio.pi()
        self.timer=0
        self.running=True
        self.uart_set_up()

    def status(self):
        self.lcd.clear()
        ret = subprocess.run(
            ["nmcli" , "-t", "-f" ,"DEVICE,TYPE,STATE,CONNECTION" ,"device" ,"status"],
            capture_output=True,
            text=True
        )

        for line in ret.stdout.strip().splitlines():
            device , dev_type,state , connection = line.split(":")

            if dev_type == "wifi":
                self.lcd.write_string(f"Ifconf:{device}")
                sleep(1)
                self.lcd.clear()
            if state != 'connected':
                self.lcd.write_string("conn failed")
                return False 
            
            self.lcd.write_string("wifi connected")
            sleep(1)
            return True
    def write_lcd(self, text):
        with self.lcd_lock:
            self.lcd.clear()
            self.lcd.write_string(text)

    def on_connect(self,client,userdata,flags,reason_code,properties):
        print(f"Connected with result code {reason_code}")
        self.client.subscribe('/iot/cmd')
        self.client.subscribe('/iot/browser/msg')


    def restart(self):
        uart_active.clear()
        dist_timer.stop()
        with self.state_lock:
            self.shared_uid = None
        rfid_active.set()
        self.arm_irq()
        self.write_lcd("Scan RFID Card")
    def on_message(self, client, userdata, msg):
        if msg.retain:
            return
        
        raw_payload = msg.payload.decode().strip()
        print(f"Received on {msg.topic}: {raw_payload}")
        if raw_payload == "reset":
            print("Resetting session...")
            self.restart()
            return
        try:
            data = json.loads(raw_payload)
        except json.JSONDecodeError:
            print("Invalid JSON received")
            return
        command = msg.payload.decode().strip()
       
        if data.get('type') == 'auth' and data.get('ok') is True:
            print('Access granted -> Switching to UART mode')
            rfid_active.clear()
            self.pi.bb_serial_read(RX_PIN) 
            uart_active.set()
            dist_timer.start()
            self.write_lcd("Access Granted\nReading Sensors")

        elif data.get('type') == 'reset' or (data.get('type') == 'auth' and data.get('ok') is False) or command == "reset":
            print('Page Reloaded / Reset -> Switching back to RFID mode')
            self.restart()
        
        

    def connMqtt(self):
        self.client.on_connect = self.on_connect
        self.lcd.clear()
        self.lcd.write_string("Mqtt Connected !")
        self.client.on_message = self.on_message
        self.client.connect(self.broker,self.port,60)
        self.client.loop_start()
        # self.client.publish(self.topic,"Hello from Raspberry pi")

    def arm_irq(self):
        with self.spi_lock:
            self.reader.AntennaOn()
            self.reader.Write_MFRC522(ComIEnReg, 0xA0)  # Enable RxIEn + active-low IRQ
            self.reader.Write_MFRC522(ComIrqReg, 0x7F)  # Clear all interrupt flags
    def ping_rfid(self):
        with self.spi_lock:
            # Clear FIFO and IRQ flags, load REQA (0x26), start Transceive, set BitFramingReg=0x87
            self.reader.Write_MFRC522(self.reader.FIFOLevelReg, 0x80)  # Flush FIFO
            self.reader.Write_MFRC522(ComIrqReg, 0x7F)
            self.reader.Write_MFRC522(self.reader.FIFODataReg, 0x26)
            self.reader.Write_MFRC522(self.reader.CommandReg, 0x0C)
            self.reader.Write_MFRC522(self.reader.BitFramingReg, 0x87)

    def gpio_edge_callback(self):
        now = monotonic()
        if now - self.last_scan_time < 1.5:
            with self.spi_lock:
                self.reader.Write_MFRC522(ComIrqReg, 0x7F)
            return

        with self.spi_lock:
            irq_val = self.reader.Read_MFRC522(ComIrqReg)
            err_val = self.reader.Read_MFRC522(self.reader.ErrorReg)

            # Check RxIRq (0x20) is set and no collision/protocol errors (0x1B)
            if (irq_val & 0x20) and not (err_val & 0x1B):
                (status, uid) = self.reader.MFRC522_Anticoll()
                if status == self.reader.MI_OK and len(uid) >= 4:
                    uid_hex = "".join([f"{b:02X}" for b in uid[:4]])
                    with self.state_lock:
                        self.shared_uid = uid_hex
                    self.last_scan_time = now

            # Re-arm IRQ for next scan
            self.reader.AntennaOn()
            self.reader.Write_MFRC522(ComIEnReg, 0xA0)
            self.reader.Write_MFRC522(ComIrqReg, 0x7F)

        
    def pip_uid(self):
        with self.state_lock:
            uid = self.shared_uid
            self.shared_uid = None 
            return uid

    def rfid_loop(self):
        while True:
            rfid_active.wait()
            self.ping_rfid()
            sleep(0.1)
            uid = self.pip_uid()
            if uid is not None:
                print(f"[IRQ] Card detected! UID: {uid}")
                d = {"id":uid,"type": "auth"}
                d = json.dumps(d)
                self.client.publish('/iot/login',d)
                self.write_lcd(f"UID: {uid}")
    
    def get_rssi(self):
        try:
            output = subprocess.check_output(["iwconfig", "wlan0"], stderr=subprocess.DEVNULL).decode("utf-8")
            match = re.search(r"Signal level=(-\d+) dBm", output)
            if match:
                return int(match.group(1))
        except Exception:
            pass
        return -100
    def uart_set_up(self):
        
        if not self.pi.connected:
            raise RuntimeError("pigpiod is not running. Run: sudo systemctl start pigpiod")

        self.pi.set_mode(RX_PIN, pigpio.INPUT)
        self.pi.set_pull_up_down(RX_PIN, pigpio.PUD_UP)

        try:
            self.pi.bb_serial_read_close(RX_PIN)
        except pigpio.error:
            pass

        self.pi.bb_serial_read_open(RX_PIN, BAUDRATE, 8)
        print(f"Listening on GPIO {RX_PIN} (Physical Pin 38) at {BAUDRATE} baud...")
    def uart_loop(self):

        decoder = json.JSONDecoder()
        buf = ""

        try:
            while True:

                if not uart_active.is_set():
                    bug = ""
                    uart_active.wait()
                    self.pi.bb_serial_read(RX_PIN)
                count, data = self.pi.bb_serial_read(RX_PIN)
                if count > 0:
                    buf += bytes(data).decode("utf-8", errors="ignore")

                    # Find the start of a JSON object '{' and discard any partial startup garbage before it
                    start = buf.find("{")
                    if start == -1:
                        buf = ""  # No '{' yet, clear noise
                    else:
                        buf = buf[start:]
                        while buf:
                            try:
                                # Automatically finds the matching '}' and parses the complete JSON object
                                payload, end_idx = decoder.raw_decode(buf)
                                print("Received JSON:", payload)
                                
                                if isinstance(payload, dict):
                                    enriched = {**payload, "signal": self.get_rssi()}
                                    msg = json.dumps(enriched)
                                else:
                                    msg = json.dumps({"data": payload, "signal": self.get_rssi()})
                                self.client.publish('/iot/sensor', msg)
                                # Remove the parsed JSON from buffer and look for the next '{'
                                buf = buf[end_idx:].lstrip()
                                next_start = buf.find("{")
                                buf = buf[next_start:] if next_start != -1 else ""
                            except json.JSONDecodeError:
                                # Incomplete JSON object (still waiting for closing '}'), wait for next UART chunk
                                break
            
                sleep(0.01)
        except KeyboardInterrupt:
            print("\nStopped.")
        finally:
            self.pi.bb_serial_read_close(RX_PIN)
            self.pi.stop()
lcd = CharLCD('PCF8574',0x27)
reader = MFRC522()
run = Node(lcd,client,reader)
run.status()
run.connMqtt()
irq_btn = Button(IRQ_PIN, pull_up=True, bounce_time=None)
irq_btn.when_pressed = run.gpio_edge_callback

run.arm_irq()

threading.Thread(target=run.rfid_loop,daemon=True).start()
threading.Thread(target=run.uart_loop,daemon=True).start()

try:
    while True:
        sleep(1)
except KeyboardInterrupt:
    running = False
    if timer:
        timer.cancel()
    client.loop_stop()
    run.pi.stop()
    

