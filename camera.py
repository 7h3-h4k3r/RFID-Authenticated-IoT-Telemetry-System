import socketserver
import subprocess
import threading
import time
from http import server

STREAM_PATH = "/stream.mjpg"
PORT = 8000

class CameraManager:
    def __init__(self):
        self.process = None
        self.frame = None
        self.frame_id = 0
        self.condition = threading.Condition()
        self.clients = 0
        self.lock = threading.Lock()

    def add_client(self):
        with self.lock:
            self.clients += 1
            print(f"[INFO] Active clients: {self.clients}")
            if self.clients == 1:
                self._start()

    def remove_client(self):
        with self.lock:
            self.clients = max(0, self.clients - 1)
            print(f"[INFO] Client left. Active clients: {self.clients}")
            if self.clients == 0:
                self._stop()

    def _start(self):
        print("[+] Starting rpicam-vid...")
        self.frame = None
        cmd = [
            "rpicam-vid",
            "-t", "0",
            "--codec", "mjpeg",
            "--width", "640",
            "--height", "480",
            "--framerate", "20",
            "--flush",
            "--nopreview",
            "-o", "-"
        ]
        # stderr=None போட்டா rpicam-vid error ஏதாவது இருந்தா terminal-ல காட்டும்
        self.process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=None,
            bufsize=0
        )
        threading.Thread(target=self._read_frames, daemon=True).start()

    def _stop(self):
        if self.process:
            print("[-] Stopping rpicam-vid...")
            self.process.terminate()
            self.process.wait()
            self.process = None
            self.frame = None

    def _read_frames(self):
        buffer = b""
        first_frame = True
        while self.process and self.process.poll() is None:
            chunk = self.process.stdout.read(8192)
            if not chunk:
                break
            buffer += chunk
            while True:
                start = buffer.find(b'\xff\xd8')
                end = buffer.find(b'\xff\xd9', start + 2) if start != -1 else -1
                if start != -1 and end != -1:
                    jpg = buffer[start:end + 2]
                    buffer = buffer[end + 2:]
                    with self.condition:
                        self.frame = jpg
                        self.frame_id += 1
                        self.condition.notify_all()
                    if first_frame:
                        print(f"[LIVE] Streaming started ({len(jpg)} bytes/frame)!")
                        first_frame = False
                else:
                    break

cam = CameraManager()

class StreamingHandler(server.BaseHTTPRequestHandler):
    # protocol_version = "HTTP/1.1" <-- இதை கண்டிப்பா நீக்கணும்!

    def do_GET(self):

        if self.path.split('?')[0] in (STREAM_PATH, "/"):
            self.send_response(200)
            self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
            self.send_header('Pragma', 'no-cache')
            self.send_header('Expires', '0')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=FRAME')
            self.end_headers()

            cam.add_client()
            last_id = -1
            try:
                while True:
                    with cam.condition:
                        cam.condition.wait_for(lambda: cam.frame_id != last_id, timeout=5.0)
                        if cam.frame_id == last_id or cam.frame is None:
                            continue
                        frame = cam.frame
                        last_id = cam.frame_id

                    header = (
                        f"--FRAME\r\n"
                        f"Content-Type: image/jpeg\r\n"
                        f"Content-Length: {len(frame)}\r\n\r\n"
                    ).encode('ascii')

                    self.wfile.write(header + frame + b"\r\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                cam.remove_client()
        else:
            self.send_error(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass

class StreamingServer(socketserver.ThreadingMixIn, server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True

if __name__ == '__main__':
    print(f"[READY] Listening on http://0.0.0.0:{PORT}{STREAM_PATH}")
    try:
        server = StreamingServer(('0.0.0.0', PORT), StreamingHandler)
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[EXIT] Shutting down...")
        cam._stop()