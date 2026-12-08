import json
import threading
import time
import pigpio
from . import client
TRIG_PIN = 17
ECHO_PIN = 27
INTERVAL = 5.0

pi = pigpio.pi()
if not pi.connected:
    raise RuntimeError("pigpiod is not running")

pi.set_mode(TRIG_PIN, pigpio.OUTPUT)
pi.set_mode(ECHO_PIN, pigpio.INPUT)
pi.write(TRIG_PIN, 0)

def get_distance():
    pi.gpio_trigger(TRIG_PIN, 10, 1)

    timeout = time.monotonic() + 0.04
    while pi.read(ECHO_PIN) == 0:
        if time.monotonic() > timeout:
            return None
    pulse_start = time.monotonic()

    timeout = time.monotonic() + 0.04
    while pi.read(ECHO_PIN) == 1:
        if time.monotonic() > timeout:
            return None
    pulse_end = time.monotonic()

    return round(((pulse_end - pulse_start) * 34300) / 2, 2)

class RepeatingTimer:
    def __init__(self, interval, function):
        self.interval = interval
        self.function = function
        self._timer = None
        self._lock = threading.Lock()
        self.is_running = False
        self.client = client

    def _run(self):
        self.is_running = False
        self.function()
        with self._lock:
            if self._should_repeat:
                self._schedule()

    def _schedule(self):
        self._timer = threading.Timer(self.interval, self._run)
        self._timer.daemon = True
        self._timer.start()
        self.is_running = True

    def start(self):
        with self._lock:
            self._should_repeat = True
            if not self.is_running:
                self._schedule()
                print("Timer STARTED.")

    def stop(self):
        with self._lock:
            self._should_repeat = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            self.is_running = False
            print("Timer STOPPED.")

def read_and_print():
    payload = {"sensor": "DIST", "dist": get_distance()}
    client.publish('/iot/sensor', json.dumps(payload))