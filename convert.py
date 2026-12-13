"""Decode distinct radio subsongs to AAC and preserve their archive paths."""
import json
import os
import re
import shutil
import subprocess
import struct
import tempfile
import sys
from contextlib import contextmanager
from time import monotonic
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy_source import PROJECT

OUT = PROJECT / 'data' / 'Extracted'
DEST = PROJECT / 'data' / 'M4A'
CLI = os.environ.get('VGMSTREAM_CLI') or shutil.which('vgmstream-cli') or str(PROJECT/'bin/vgmstream-cli-macos-arm64')


def decoder_input(source, tmp):
    # vgmstream rejects large seek tables in long PC radio mixes. Its streamed
    # AUD reader uses only the first block-table entry (the sample rate).
    with source.open('rb') as bank:
        header = bank.read(48)
        table = struct.unpack_from('<Q', header)[0]
        if table <= 0x20000 or struct.unpack_from('<I', header, 16)[0]:
            return source
        bank.seek(table)
        entry = bank.read(8)
    adapted = Path(tmp)/'stream.ivaud'
    shutil.copyfile(source, adapted)
    with adapted.open('r+b') as bank:
        bank.write(struct.pack('<Q', 28))
        bank.seek(28)
        bank.write(entry)
    return adapted


def convert(job):
    (digest, sub), paths = job
    source = OUT/'banks'/digest[:2]/(digest+'.ivaud')
    dest = DEST/paths[0]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            wav = Path(tmp)/'audio.wav'
            encoded = Path(tmp)/'audio.m4a'
            subprocess.run([CLI,'-i','-s',str(sub),'-o',str(wav),str(decoder_input(source,tmp))],check=True,stdout=subprocess.DEVNULL)
            subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(wav),'-c:a','aac','-b:a','192k',str(encoded)],check=True)
            encoded.replace(dest)
    for rel in paths[1:]:
        link = DEST/rel
        link.parent.mkdir(parents=True, exist_ok=True)
        if not link.exists():
            os.link(dest,link)


def archive_tracks(rows):
    used = set()
    for row in rows:
        streams = {}
        for stream in row['streams']:
            streams.setdefault(stream['subsong'], stream)
        for sub, stream in streams.items():
            name = row['name'].split('/')[-1] if len(streams) == 1 else stream['name'] or stream['hash']
            base = re.sub(r'[^\w.-]+', '_', name)
            label = base
            serial = 1
            while label.casefold() in used:
                serial += 1
                label = f"{base}_{serial}"
            used.add(label.casefold())
            yield row, stream, label + '.m4a'


def export_tracks():
    from layout import plan
    from run import save
    tracks, versions = plan(archive_tracks)
    save(DEST/'radio_versions.json',versions)
    for path, (row,stream,legacy) in tracks.items():
        cached = DEST.parent/'M4A-before-versions'/legacy
        target = DEST/path
        if not target.exists() and cached.is_file():
            target.parent.mkdir(parents=True,exist_ok=True)
            os.link(cached,target)
        yield path,row,stream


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


def main():
    print("Подготовка списка M4A…", flush=True)
    jobs = {}
    for path, row, stream in export_tracks():
        jobs.setdefault((row['sha256'],stream['subsong']),[]).append(path)
    with progress("Сборка M4A", len(jobs)) as show, ThreadPoolExecutor(4) as pool:
        pending = [pool.submit(convert, job) for job in jobs.items()]
        try:
            for count, future in enumerate(as_completed(pending), 1):
                future.result()
                show(count)
        except BaseException:
            for future in pending:
                future.cancel()
            raise
    print(len(jobs),'unique audio files')

if __name__ == '__main__':
    main()
