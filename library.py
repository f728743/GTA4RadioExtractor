"""Describe the available encoded audio and install it in RPFRadio.iOS."""
import argparse
import json
import sys
from pathlib import Path

from convert import DEST, export_tracks
from run import save


def describe():
    stations = []
    tracks = {}
    pools = {}
    for relative, row, stream in export_tracks():
        if not (DEST/relative).is_file():
            continue
        key = relative.as_posix()
        tracks[key] = dict(path=key, title=relative.stem,
                           duration=stream['samples']/stream['rate'])
        pools.setdefault(relative.parent.name, []).append(key)
    for archive, pool in pools.items():
        next_music = [dict(to='music', weights=[1])]
        rules = dict(fallback='music', table=dict(first=next_music, music=next_music),
                     history={}, sequential=[])
        stations.append(dict(name=archive, kind='radio', programmeType='assembled',
                             playlist=dict(pools=dict(music=pool), voices={}, rules=rules)))
    if not tracks:
        raise ValueError('Сначала запустите 2 Build M4A.command')
    save(DEST/'rpf_radio.json', dict(version=1, title='Grand Theft Auto IV',
         timeZone='America/New_York', stations=stations, tracks=tracks, radioVersions=json.loads((DEST/"radio_versions.json").read_text())))
    print(f'Архивов: {len(stations)}, записей M4A: {len(tracks)}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest='command', required=True)
    cmds.add_parser('describe')
    copy = cmds.add_parser('copy')
    copy.add_argument('--device')
    copy.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if args.command == 'describe':
        describe()
        return
    helper = Path(__file__).resolve().parents[2]/'GTA6Radio/GTA6RadioExtractor'
    sys.path.insert(0, str(helper))
    from gta6radio.simulator import install
    install(DEST, args.device, args.dry_run)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
