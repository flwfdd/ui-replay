import argparse
import time
import sys
import os
import signal
import subprocess
import json
import logging
import re
import shutil
import stat
from adbutils import adb
from utils.adb_monitor import AdbMonitor
from utils.normalizer import LogNormalizer

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

def check_scrcpy_installed():
    """Check if scrcpy is available."""
    scrcpy_path = os.environ.get("SCRCPY_PATH", "scrcpy")
    try:
        subprocess.run([scrcpy_path, "--version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return scrcpy_path
    except (subprocess.CalledProcessError, FileNotFoundError):
        logger.error("scrcpy not found. Please install scrcpy or set SCRCPY_PATH environment variable.")
        return None

def get_device_info(device):
    """Capture screen resolution and input device limits."""
    info = {}
    
    # 1. Screen Resolution
    try:
        output = device.shell("wm size")
        # Physical size: 1080x1920
        match = re.search(r"Physical size: (\d+)x(\d+)", output)
        if match:
            info["width"] = int(match.group(1))
            info["height"] = int(match.group(2))
        else:
            logger.warning("Could not parse wm size output")
    except Exception as e:
        logger.error(f"Error getting screen size: {e}")

    # 2. Input Device Limits (getevent -p)
    try:
        output = device.shell("getevent -p")
        # We need to parse this to find max values for ABS_MT_POSITION_X (0035) and Y (0036)
        # Format involves "add device X: /dev/input/eventY" followed by events.
        
        current_device = None
        device_limits = {}
        
        lines = output.splitlines()
        for line in lines:
            line = line.strip()
            if line.startswith("add device"):
                # add device 1: /dev/input/event12
                match = re.search(r"add device \d+: (/dev/input/event\d+)", line)
                if match:
                    current_device = match.group(1)
                    device_limits[current_device] = {}
            elif current_device and line.startswith("0035"): # ABS_MT_POSITION_X
                # 0035  : value 0, min 0, max 32767, fuzz 0, flat 0, resolution 0
                match = re.search(r"max (\d+)", line)
                if match:
                    device_limits[current_device]["max_x"] = int(match.group(1))
            elif current_device and line.startswith("0036"): # ABS_MT_POSITION_Y
                match = re.search(r"max (\d+)", line)
                if match:
                    device_limits[current_device]["max_y"] = int(match.group(1))
        
        info["input_devices"] = device_limits
        
    except Exception as e:
        logger.error(f"Error getting input device info: {e}")

    return info

def setup_adb_proxy(output_dir):
    """
    Setup the ADB proxy environment.
    Returns the modified environment dict.
    """
    # 1. Find real adb
    real_adb = shutil.which("adb")
    if not real_adb:
        logger.error("Could not find 'adb' in PATH.")
        return None
    
    # 2. Create proxy bin directory
    proxy_bin_dir = os.path.join(os.path.abspath(output_dir), "proxy_bin")
    if not os.path.exists(proxy_bin_dir):
        os.makedirs(proxy_bin_dir)
        
    # 3. Create 'adb' executable in proxy_bin
    # We can symlink or copy utils/adb_proxy.py
    # Since we are in python, let's locate utils/adb_proxy.py relative to this script
    base_dir = os.path.dirname(os.path.abspath(__file__))
    proxy_script_src = os.path.join(base_dir, "utils", "adb_proxy.py")
    proxy_script_dst = os.path.join(proxy_bin_dir, "adb")
    
    if os.path.exists(proxy_script_dst):
        os.remove(proxy_script_dst)
        
    # Symlink might not work well on Windows without admin, but this is macOS
    # Copying is safer or just writing a wrapper script
    # Let's copy the content to ensure it works standalone
    shutil.copy(proxy_script_src, proxy_script_dst)
    
    # Make executable
    st = os.stat(proxy_script_dst)
    os.chmod(proxy_script_dst, st.st_mode | stat.S_IEXEC)
    
    # 4. Prepare Environment
    env = os.environ.copy()
    env["PATH"] = f"{proxy_bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["REAL_ADB_PATH"] = real_adb
    env["ADB_TRACE_LOG"] = os.path.join(os.path.abspath(output_dir), "adb_trace.jsonl")
    
    logger.info(f"ADB Proxy setup at {proxy_bin_dir}")
    logger.info(f"Real ADB: {real_adb}")
    logger.info(f"ADB Trace Log: {env['ADB_TRACE_LOG']}")
    
    return env

def main():
    parser = argparse.ArgumentParser(description="Android UI Recorder (Phase 1 & 2)")
    parser.add_argument("--serial", help="Device serial number")
    parser.add_argument("--out", default="record_output", help="Output directory")
    parser.add_argument("--command", help="Command to run the UI Agent (e.g. 'uv run agent.py')")
    args = parser.parse_args()

    # Check dependencies
    scrcpy_path = check_scrcpy_installed()
    if not scrcpy_path:
        sys.exit(1)

    # Setup output directory
    if not os.path.exists(args.out):
        os.makedirs(args.out)
        logger.info(f"Created output directory: {args.out}")

    # Connect to device
    try:
        device = adb.device(args.serial)
        logger.info(f"Connected to device: {device.serial}")
    except Exception as e:
        logger.error(f"Could not connect to device: {e}")
        sys.exit(1)

    # Capture Device Info (Phase 2 Requirement)
    logger.info("Capturing device info...")
    device_info = get_device_info(device)
    with open(os.path.join(args.out, "device_info.json"), "w") as f:
        json.dump(device_info, f, indent=2)

    # Start Video Recording (Thread A)
    video_path = os.path.join(args.out, "raw_video.mp4")
    cmd = [scrcpy_path, "-s", device.serial, "--no-control", "--record", video_path]
    
    logger.info(f"Starting video recording: {' '.join(cmd)}")
    video_process = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    
    # Start Log Recording (Thread B)
    events_path = os.path.join(args.out, "raw_events.txt")
    monitor = AdbMonitor(device.serial)
    monitor.start(events_path)

    try:
        logger.info("Waiting for recorders to stabilize...")
        time.sleep(2)

        if args.command:
            # Run the UI Agent with Proxy
            logger.info(f"Running UI Agent command: {args.command}")
            proxy_env = setup_adb_proxy(args.out)
            
            if proxy_env:
                # Use shell=True to handle complex commands like "uv run ..."
                agent_process = subprocess.Popen(
                    args.command, 
                    shell=True, 
                    env=proxy_env,
                    cwd=os.getcwd() # Or args.out? Usually current dir
                )
                
                # Wait for agent to finish
                return_code = agent_process.wait()
                logger.info(f"UI Agent finished with exit code {return_code}")
            else:
                logger.error("Failed to setup ADB proxy. Aborting command execution.")
                
        else:
            # Manual Mode
            logger.info("Recording in progress... Perform your actions on the device.")
            logger.info("Press Ctrl+C to stop recording.")

            while True:
                time.sleep(1)

    except KeyboardInterrupt:
        logger.info("\nStopping recording...")
    except Exception as e:
        logger.error(f"An error occurred: {e}")
    finally:
        monitor.stop()
        
        if video_process.poll() is None:
            logger.info("Stopping scrcpy...")
            video_process.send_signal(signal.SIGINT)
            try:
                video_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                logger.warning("scrcpy did not exit gracefully, killing...")
                video_process.kill()
        
        # Phase 2: Processing
        logger.info("Processing recording (Phase 2)...")
        try:
            normalizer = LogNormalizer(args.out)
            normalizer.process()
            logger.info(f"Processing complete. Output: {os.path.join(args.out, 'trace.jsonl')}")
        except Exception as e:
            logger.error(f"Error during processing: {e}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    main()
