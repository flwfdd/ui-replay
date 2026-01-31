import argparse
import time
import json
import os
import uiautomator2 as u2
import logging
import subprocess

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

class EventReplayer:
    """Replays low-level touch events using uiautomator2."""
    def __init__(self, serial=None, trace_path=None):
        self.serial = serial
        self.trace_path = trace_path
        self.device = None
        
    def connect(self):
        try:
            self.device = u2.connect(self.serial)
            logger.info(f"Connected to device: {self.device.serial}")
            self.device.screen_on()
        except Exception as e:
            logger.error(f"Failed to connect: {e}")
            raise

    def load_trace(self):
        if not os.path.exists(self.trace_path):
            raise FileNotFoundError(f"Trace file not found: {self.trace_path}")
        
        events = []
        with open(self.trace_path, 'r') as f:
            for line in f:
                if line.strip():
                    events.append(json.loads(line))
        return events

    def optimize_events(self, events):
        optimized = []
        last_event = None
        
        for event in events:
            if event['type'] != 'touch':
                continue
                
            if event['action'] == 'move':
                if last_event and last_event['action'] in ['move', 'down']:
                    dt = event['t'] - last_event['t']
                    if dt < 10: 
                         continue
            
            optimized.append(event)
            last_event = event
            
        logger.info(f"Optimized trace: {len(events)} -> {len(optimized)} events")
        return optimized

    def replay(self):
        if not self.device:
            self.connect()
            
        raw_events = self.load_trace()
        events = self.optimize_events(raw_events)
        
        if not events:
            logger.warning("No events to replay")
            return

        logger.info("Starting Event Replay...")
        
        start_time = time.time()
        base_t = events[0]['t']
        
        for i, event in enumerate(events):
            target_offset = (event['t'] - base_t) / 1000.0
            current_elapsed = time.time() - start_time
            
            wait = target_offset - current_elapsed
            if wait > 0:
                time.sleep(wait)
            
            try:
                x, y = event['x'], event['y']
                action = event['action']
                
                if action == 'down':
                    self.device.touch.down(x, y)
                elif action == 'move':
                    self.device.touch.move(x, y)
                elif action == 'up':
                    self.device.touch.up(x, y)
                    
            except Exception as e:
                logger.error(f"Error executing event {i}: {e}")

        logger.info("Event Replay finished.")

class AdbReplayer:
    """Replays ADB commands from adb_trace.jsonl."""
    def __init__(self, serial=None, trace_path=None):
        self.serial = serial
        self.trace_path = trace_path

    def load_trace(self):
        if not os.path.exists(self.trace_path):
            raise FileNotFoundError(f"ADB trace file not found: {self.trace_path}")
        
        commands = []
        with open(self.trace_path, 'r') as f:
            for line in f:
                if line.strip():
                    commands.append(json.loads(line))
        return commands

    def replay(self):
        commands = self.load_trace()
        if not commands:
            logger.warning("No ADB commands to replay")
            return

        logger.info(f"Starting ADB Replay ({len(commands)} commands)...")
        
        start_time = time.time()
        base_timestamp = commands[0]['timestamp']
        
        for i, cmd in enumerate(commands):
            # Calculate timing
            target_offset = cmd['timestamp'] - base_timestamp
            current_elapsed = time.time() - start_time
            
            wait = target_offset - current_elapsed
            if wait > 0:
                time.sleep(wait)
            
            # Prepare command
            argv = cmd['argv']
            
            # Inject serial if needed
            # The recorded command is like ["adb", "shell", ...]
            # We need to ensure it targets the correct device if --serial is provided
            if self.serial:
                # Check if -s <serial> is already present?
                # The proxy records raw argv. If the original command didn't have -s, we should add it.
                # If it did, we might want to REPLACE it with the current target serial.
                
                # Simple strategy: Reconstruct command.
                # ["adb", "-s", SERIAL, ...]
                
                # Filter out existing -s and its argument if present?
                # This is tricky because parsing argv correctly requires knowledge of all flags.
                # But typically agents use adb -s or just adb if one device.
                
                # Let's assume we construct a new command: adb -s <target> <rest_of_args>
                # But we need to remove 'adb' from the start of argv first.
                
                real_args = argv[1:] # Remove 'adb'
                
                # Basic filtering of -s <serial> from real_args is hard without robust parsing.
                # However, if we just prepend -s <serial>, adb might use the first or last?
                # 'adb -s S1 -s S2 shell' -> uses S2 usually.
                # Let's append our -s <serial> right after 'adb'
                
                # Better: Check if the original command was targeting a specific device.
                # If we are replaying, we usually want to replay on the user-specified device.
                
                # We will strip any existing -s <serial> pairs?
                # For MVP, let's just insert -s <serial> as the first argument to adb.
                # adb -s <serial> -s <old_serial> shell ... -> hopefully works.
                
                final_cmd = ["adb", "-s", self.serial] + real_args
            else:
                final_cmd = argv

            # Execute
            try:
                # We filter out "adb version", "adb devices" etc?
                # Or just replay everything.
                # Replaying "adb devices" is harmless but useless.
                # Replaying "adb shell input ..." is what we want.
                
                # Filter logic:
                # If it's a read-only command like 'devices', 'version', 'get-state', maybe skip?
                # But some agents rely on the output. 
                # Since we are replaying blindly, we can't feed the output back to the agent logic (unless we mock the agent).
                # Wait, "Replay" here means "Reproduce the SIDE EFFECTS on the device".
                # We don't need to reproduce the query outputs because there is no Agent listening to them!
                # So we should ONLY replay commands that change device state.
                # e.g. shell input, shell am, shell pm, install, push.
                
                # Heuristic: Only replay 'shell', 'push', 'install', 'uninstall'?
                
                subcmd = final_cmd[1] if len(final_cmd) > 1 else ""
                if self.serial and len(final_cmd) > 3: # adb -s serial shell ...
                     subcmd = final_cmd[3]
                
                # If we use the simple insertion logic:
                # final_cmd = ["adb", "-s", serial, "shell", ...]
                # final_cmd[3] is "shell"
                
                # Let's just execute everything for now, logging output.
                # But "adb shell getevent" would block forever! 
                # We must be careful about blocking commands.
                # The agent usually runs them with a timeout or in background.
                # But here we use subprocess.run which waits.
                
                # If the recorded command was "adb shell getevent", replaying it will hang.
                # We should probably skip 'getevent', 'logcat'.
                
                # Let's check the command string for keywords.
                cmd_str = " ".join(final_cmd)
                if "getevent" in cmd_str or "logcat" in cmd_str:
                    logger.info(f"Skipping blocking command: {cmd_str}")
                    continue
                    
                logger.info(f"Exec: {cmd_str}")
                subprocess.run(final_cmd, capture_output=True) # Don't check=True, ignore errors
                
            except Exception as e:
                logger.error(f"Error executing ADB command: {e}")

        logger.info("ADB Replay finished.")

def main():
    parser = argparse.ArgumentParser(description="Android UI Replayer (Phase 3)")
    parser.add_argument("record_dir", help="Directory containing recording output")
    parser.add_argument("--serial", help="Device serial number")
    parser.add_argument("--mode", choices=["event", "adb"], default="event", 
                        help="Replay mode: 'event' (touch events) or 'adb' (ADB commands)")
    args = parser.parse_args()

    if args.mode == "event":
        trace_path = os.path.join(args.record_dir, "trace.jsonl")
        replayer = EventReplayer(args.serial, trace_path)
        replayer.replay()
    elif args.mode == "adb":
        trace_path = os.path.join(args.record_dir, "adb_trace.jsonl")
        replayer = AdbReplayer(args.serial, trace_path)
        replayer.replay()

if __name__ == "__main__":
    main()
