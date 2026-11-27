"""Exercise the actual OpenCV IP input through a local MJPEG HTTP endpoint."""
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np
from PyQt6 import QtTest


def test_live_ip_stream_and_disconnect(window):
    stop = threading.Event()
    image = np.random.default_rng(1).integers(0,256,(240,320,3),dtype=np.uint8)
    ok, jpeg = cv2.imencode(".jpg",image)
    assert ok
    payload = jpeg.tobytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type","multipart/x-mixed-replace; boundary=frame")
            self.end_headers()
            try:
                while not stop.is_set():
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "+str(len(payload)).encode()+b"\r\n\r\n"+payload+b"\r\n")
                    self.wfile.flush()
                    stop.wait(.035)
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = ThreadingHTTPServer(("127.0.0.1",0),Handler)
    thread = threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        window.camera_panel.source_combo.setCurrentText("ip")
        window.camera_panel.input_edit.setText(f"http://127.0.0.1:{server.server_port}/stream")
        window.on_connect()
        deadline = time.monotonic()+8
        while window.shared_state.latest is None and time.monotonic()<deadline:
            QtTest.QTest.qWait(50)
        packet = window.shared_state.latest
        assert packet is not None
        assert packet.frame.shape==(240,320,3)
        QtTest.QTest.qWait(300)
        assert window.shared_state.latest.frame_index>packet.frame_index
        stop.set()
        server.shutdown()
        deadline = time.monotonic()+12
        while window.camera is not None and time.monotonic()<deadline:
            QtTest.QTest.qWait(50)
        assert window.camera is None
        assert window.video_panel.connect_btn.text()=="Connect"
    finally:
        stop.set()
        server.shutdown()
        server.server_close()
        window.on_disconnect()
        thread.join(2)
