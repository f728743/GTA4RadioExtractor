import sys
from contextlib import contextmanager
from time import monotonic


@contextmanager
def progress(label, total):
    terminal = sys.stdout.isatty()
    width = len(str(total))
    bar_width = 24
    denominator = max(1, total)
    log_interval = max(1, min(100, total // 10))
    next_update = 0.0

    def show(count):
        nonlocal next_update
        now = monotonic()
        if count not in (0, 1, total):
            if (terminal and now < next_update) or (not terminal and count % log_interval != 0):
                return
        next_update = now + 0.15
        filled = count * bar_width // denominator
        bar = "=" * filled + "-" * (bar_width - filled)
        percent = count * 100 // denominator
        line = f"{label} [{bar}] {count:>{width}}/{total} {percent:3d}%"
        if terminal:
            print("\r" + line, end="", flush=True)
        else:
            print(line, flush=True)

    show(0)
    try:
        yield show
    finally:
        if terminal:
            print(flush=True)
