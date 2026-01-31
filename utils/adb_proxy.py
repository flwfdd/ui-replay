#!/usr/bin/env python3
import sys
import os
import subprocess
import time
import json
import logging

# Setup basic logging to stderr so it doesn't interfere with stdout
logging.basicConfig(level=logging.INFO, format='[ADB_PROXY] %(message)s', stream=sys.stderr)

def main():
    # 1. Get arguments
    args = sys.argv[1:]
    
    # 2. Identify configuration from environment
    real_adb = os.environ.get("REAL_ADB_PATH")
    log_file = os.environ.get("ADB_TRACE_LOG")
    
    if not real_adb:
        # Fallback: try to find adb in PATH, excluding this script's directory?
        # This is risky if we are in the path. 
        # Better to fail if REAL_ADB_PATH is not set, or try a default.
        logging.error("REAL_ADB_PATH environment variable is not set.")
        sys.exit(1)
        
    if not log_file:
        logging.warning("ADB_TRACE_LOG not set, commands will not be recorded.")

    # 3. Record command
    if log_file:
        try:
            entry = {
                "timestamp": time.time(),
                "argv": ["adb"] + args,
                "cwd": os.getcwd()
            }
            # Use append mode, line buffered
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
        except Exception as e:
            logging.error(f"Failed to log command: {e}")

    # 4. Forward execution to real adb
    # We pass stdin/stdout/stderr directly
    try:
        # Use subprocess.run for simplicity, capturing return code
        # We don't use capture_output=True because we want real-time streaming to stdout/stderr
        result = subprocess.run(
            [real_adb] + args,
            stdin=sys.stdin,
            stdout=sys.stdout,
            stderr=sys.stderr
        )
        sys.exit(result.returncode)
    except KeyboardInterrupt:
        # Pass interrupt to adb? subprocess handles it usually
        sys.exit(130)
    except Exception as e:
        logging.error(f"Failed to execute real adb: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
