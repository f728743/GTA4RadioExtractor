from pathlib import Path
import os
import shutil
import argparse
import logging
from collections import Counter

PROJECT = Path(__file__).resolve().parent
SOURCE = PROJECT.parent/'GTA4RadioSource'

def selected(rel):
    path = rel.as_posix().lower()
    name = rel.name.lower()
    if name.startswith('.'):
        return False
    if name.endswith('.rpf'):
        return '/pc/audio/sfx/' in '/' + path and name.startswith('radio_')
    if len(rel.parts) == 1:
        return name == 'gtaiv.exe' or name.endswith('.bat')
    if name.endswith('.gxt'):
        return True
    if '/audio/config/' in '/' + path:
        return name in {'game.dat16', 'sounds.dat15'} or '_radio_' in name
    return (name in {'radiohud.dat', 'radiologo.dat', 'setup2.xml'}
            or name.endswith('.xml') and ('radio' in name or '_audio' in name))


def copy(src, keep_existing=False):
    root = Path(src).resolve(strict=True)
    logger = logging.getLogger(__name__)
    counts = Counter()

    def scan_error(error):
        counts['failed'] += 1
        logger.error("SCAN ERROR %r", error)

    for directory, dirs, filenames in os.walk(root, onerror=scan_error):
        dirs.sort()
        for name in sorted(filenames):
            orig = Path(directory) / name
            rel = orig.relative_to(root)
            if name.startswith('.') or name.endswith('.partial') or not selected(rel):
                continue
            dest = SOURCE / rel
            tmp = dest.with_name(dest.name + '.partial')
            stage = 'stat'
            try:
                info = orig.stat()
                if info.st_size == 0:
                    raise OSError("Empty source file")
                if dest.exists() and (keep_existing or (
                    dest.stat().st_size == info.st_size
                    and int(dest.stat().st_mtime) == int(info.st_mtime)
                )):
                    counts['skipped'] += 1
                    logger.info("SKIP %r", str(rel))
                    continue
                logger.info("COPY %r -> %r (%d bytes)", str(orig), str(dest), info.st_size)
                stage = 'create directory'
                dest.parent.mkdir(parents=True, exist_ok=True)
                stage = 'read/write'
                with orig.open('rb') as source, tmp.open('wb') as target:
                    shutil.copyfileobj(source, target, length=1024 * 1024)
                stage = 'verify size'
                if tmp.stat().st_size != info.st_size:
                    raise OSError("Source and destination sizes differ")
                stage = 'set timestamps'
                os.utime(tmp, ns=(info.st_atime_ns, info.st_mtime_ns))
                stage = 'publish'
                tmp.replace(dest)
                counts['copied'] += 1
                logger.info("OK %r (%d bytes)", str(rel), info.st_size)
            except OSError as error:
                counts['failed'] += 1
                logger.error("FAILED %s %r -> %r: %r", stage, str(orig), str(dest), error)

    logger.info("SUMMARY copied=%d skipped=%d failed=%d",
                counts['copied'], counts['skipped'], counts['failed'])
    return counts['failed'] > 0 or not (counts['copied'] or counts['skipped'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Copy GTA IV radio resources')
    parser.add_argument('source', nargs='?', default='/Volumes/Grand Theft Auto IV')
    parser.add_argument('--keep-existing', action='store_true', help='Supplement from a partial copy')
    parser.add_argument('--log', type=Path, default=PROJECT / 'copy_source.log')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s', handlers=[
        logging.StreamHandler(), logging.FileHandler(args.log, encoding='utf-8')
    ])
    try:
        raise SystemExit(copy(args.source, args.keep_existing))
    except OSError as error:
        logging.error("SOURCE ERROR %r: %r", args.source, error)
        raise SystemExit(1)
