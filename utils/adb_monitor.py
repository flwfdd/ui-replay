import threading
import socket
from adbutils import adb

class AdbMonitor:
    def __init__(self, serial=None):
        self.device = adb.device(serial)
        self.running = False
        self.output_file = None
        self._thread = None
        self.connection = None

    def start(self, output_path):
        """Start recording input events to the specified file."""
        self.output_file = open(output_path, 'w', buffering=1) # Line buffered
        self.running = True
        self._thread = threading.Thread(target=self._run_getevent)
        self._thread.daemon = True
        self._thread.start()
        print(f"[AdbMonitor] Started recording events to {output_path}")

    def stop(self):
        """Stop recording events."""
        self.running = False
        
        # Close connection to unblock recv
        if self.connection:
            try:
                self.connection.close()
            except Exception as e:
                # Ignore NoneType error which might happen if internal socket is already gone
                if "NoneType" not in str(e):
                    print(f"[AdbMonitor] Error closing connection: {e}")
        
        # Give it a moment to finish
        if self._thread:
            self._thread.join(timeout=1.0)
            
        if self.output_file:
            try:
                if not self.output_file.closed:
                    self.output_file.flush()
                    self.output_file.close()
            except ValueError:
                pass # File might be closed already
            self.output_file = None
        print("[AdbMonitor] Stopped recording events")

    def _run_getevent(self):
        try:
            # Using adb shell getevent -l -t
            # stream=True returns an AdbConnection (socket-like)
            self.connection = self.device.shell("getevent -l -t", stream=True)
            
            while self.running:
                try:
                    # Read chunks using recv
                    chunk = self.connection.recv(4096)
                    if not chunk:
                        break
                    
                    # Write to file
                    if self.output_file and not self.output_file.closed:
                        self.output_file.write(chunk.decode('utf-8', errors='replace'))
                    
                except socket.timeout:
                    continue
                except Exception as e:
                    # If we closed the socket intentionally, we might get an error here
                    if self.running:
                        print(f"[AdbMonitor] Error reading stream: {e}")
                    break
                    
        except Exception as e:
            print(f"[AdbMonitor] Connection failed: {e}")
        finally:
            if self.connection:
                try:
                    self.connection.close()
                except:
                    pass
            # We don't close output_file here to let stop() handle it cleanly,
            # unless we crashed and stop() wasn't called.
            # But since stop() joins this thread, if we close it here, stop() sees it closed.
            # If we DON'T close it here, and the thread dies, stop() will close it.
            # If the main program crashes, OS closes it.
            # So let's NOT close it here to avoid race condition with stop()
            pass
