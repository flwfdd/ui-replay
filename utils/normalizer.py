import os
import json
import re

class LogNormalizer:
    def __init__(self, record_dir):
        self.record_dir = record_dir
        self.device_info_path = os.path.join(record_dir, "device_info.json")
        self.raw_events_path = os.path.join(record_dir, "raw_events.txt")
        self.output_path = os.path.join(record_dir, "trace.jsonl")
        
        self.device_info = self._load_device_info()
        self.screen_width = self.device_info.get("width", 1080)
        self.screen_height = self.device_info.get("height", 1920)
        self.input_devices = self.device_info.get("input_devices", {})

    def _load_device_info(self):
        if not os.path.exists(self.device_info_path):
            raise FileNotFoundError(f"Device info not found at {self.device_info_path}")
        with open(self.device_info_path, "r") as f:
            return json.load(f)

    def _parse_event_line(self, line):
        """
        Parse getevent -l -t line.
        Format example:
        [   1234.567890] /dev/input/event2: EV_ABS       ABS_MT_POSITION_X    00000123
        """
        # Regex to capture timestamp, device, type, code, value
        # Timestamp is usually [   123.456]
        match = re.match(r"\[\s*(\d+\.\d+)\]\s+(/dev/input/event\d+):\s+(\S+)\s+(\S+)\s+(\S+)", line)
        if match:
            return {
                "timestamp": float(match.group(1)),
                "device": match.group(2),
                "type": match.group(3),
                "code": match.group(4),
                "value": match.group(5) # Hex string
            }
        return None

    def process(self):
        """
        Process raw events and generate trace.jsonl.
        We only care about touch events (ABS_MT_POSITION_X/Y, BTN_TOUCH).
        """
        self._process_events_syn_driven()

    def _process_events_syn_driven(self):
        start_timestamp = None
        touch_device = None
        max_x = 32767
        max_y = 32767
        
        # Current state
        x = 0
        y = 0
        is_down = False
        was_down = False # State at previous SYN_REPORT
        
        json_lines = []
        
        with open(self.raw_events_path, "r") as f:
            for line in f:
                parsed = self._parse_event_line(line.strip())
                if not parsed:
                    continue
                
                if start_timestamp is None:
                    start_timestamp = parsed["timestamp"]
                
                t = int((parsed["timestamp"] - start_timestamp) * 1000)
                
                # Device detection
                if not touch_device:
                    if parsed["code"] in ["ABS_MT_POSITION_X", "ABS_MT_TRACKING_ID", "BTN_TOUCH"]:
                        touch_device = parsed["device"]
                        limits = self.input_devices.get(touch_device, {})
                        max_x = limits.get("max_x", 32767)
                        max_y = limits.get("max_y", 32767)
                        if max_x == 0: max_x = 32767
                        if max_y == 0: max_y = 32767
                
                if touch_device and parsed["device"] != touch_device:
                    continue

                # Parse value
                try:
                    val_str = parsed["value"]
                    if val_str == "DOWN": val = 1
                    elif val_str == "UP": val = 0
                    else: val = int(val_str, 16)
                except ValueError:
                    continue

                # Update State
                if parsed["code"] == "ABS_MT_POSITION_X":
                    if max_x > 0:
                        x = int((val / max_x) * self.screen_width)
                
                elif parsed["code"] == "ABS_MT_POSITION_Y":
                    if max_y > 0:
                        y = int((val / max_y) * self.screen_height)
                
                elif parsed["code"] == "BTN_TOUCH":
                    is_down = (val == 1)
                    
                elif parsed["code"] == "ABS_MT_TRACKING_ID":
                    if val == 4294967295: # -1
                        is_down = False
                    else:
                        is_down = True
                
                elif parsed["code"] == "SYN_REPORT":
                    # Commit state
                    if is_down and not was_down:
                        # DOWN
                        json_lines.append({"t": t, "type": "touch", "action": "down", "x": x, "y": y})
                    elif is_down and was_down:
                        # MOVE
                        if json_lines:
                            last = json_lines[-1]
                            if last["x"] != x or last["y"] != y:
                                json_lines.append({"t": t, "type": "touch", "action": "move", "x": x, "y": y})
                    elif not is_down and was_down:
                        # UP
                        json_lines.append({"t": t, "type": "touch", "action": "up", "x": x, "y": y})
                    
                    was_down = is_down

        # Write output
        with open(self.output_path, "w") as f:
            for item in json_lines:
                f.write(json.dumps(item) + "\n")
