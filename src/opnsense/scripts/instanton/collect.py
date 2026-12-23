#!/usr/local/bin/python3
"""
Poll the Instant On devices once (--once, default) or forever (--loop).
"""

import argparse
import os
import queue
import signal
import sys
import syslog
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from lib import collector  # noqa: E402
from lib.config import Config  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description='Instant On collector')
    parser.add_argument('--loop', action='store_true', help='keep polling at the configured interval')
    parser.add_argument('--quiet', action='store_true', help='do not print the summary')
    args = parser.parse_args()
    if not args.loop:
        state = collector.run(Config())
        if not args.quiet:
            import json
            print(json.dumps({'status': 'ok', 'summary': state['summary'], 'sources': state['sources'],
                              'duration_ms': state['duration_ms']}))
        return 0
    collector.log(syslog.LOG_NOTICE, 'monitor started')

    def stop(signum, frame):
        collector.close_sessions()
        collector.log(syslog.LOG_NOTICE, 'monitor stopped')
        sys.exit(0)

    # SIGUSR1 asks for a poll now. The handler only leaves a note: raising from it could
    # interrupt the poll half-way through writing its files, or land outside any handler.
    # A SimpleQueue can be filled from a handler; Event.set() can deadlock with a wait() or clear() it interrupts
    wake = queue.SimpleQueue()

    def poll_now(signum, frame):
        wake.put(True)

    signal.signal(signal.SIGUSR1, poll_now)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while True:
        while not wake.empty():
            wake.get()
        interval = 60
        started = time.time()
        try:
            cfg = Config()
            interval = max(15, cfg.int('general', 'interval'))
            collector.run(cfg, persistent=True)
        except Exception:  # keep the daemon alive, report the failure
            collector.log(syslog.LOG_ERR, 'poll crashed: %s' % traceback.format_exc().replace('\n', ' | '))
        # a request that arrived during the poll is served by the next one, at once
        try:
            wake.get(timeout=max(5, interval - (time.time() - started)))
        except queue.Empty:
            pass


if __name__ == '__main__':
    sys.exit(main())
