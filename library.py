"""Describe the available encoded audio and install it in RPFRadio.iOS."""
import argparse
import json
import sys
from pathlib import Path

from convert import DEST, export_tracks
from run import save, PROJECT
from programme import playlist


def describe():
    stations = []
    tracks = {}
    banks = {}
    lists = {}
    for relative, row, stream in export_tracks():
        key = relative.as_posix()
        if not (DEST/relative).is_file():
            raise ValueError(f'Finish Build M4A: {key}')
        tracks[key] = dict(path=key, title=relative.stem, duration=stream['samples']/stream['rate'])
        banks[key] = row['name'].split('/')[-1].upper()
    versions = json.loads((DEST/'radio_versions.json').read_text())
    templates = json.loads((PROJECT/'programmes.json').read_text())
    for station, template in templates.items():
        key = station.upper()
        intros = [p for p in versions['all']['stations'][key] if banks[p] == 'INTRO']
        for song in versions['all']['music'][key]:
            linked = [p for p in intros if Path(p).stem.rsplit('_',1)[0].lower() == Path(song).stem.lower()]
            if linked:
                tracks[song]['linked'] = linked
        def make(edition):
            return playlist(template, station, edition, versions[edition], lists, tracks, banks)
        definition = dict(name=template['name'], kind='radio', playlist=make('all'))
        if set(versions['old']['stations'][key]) != set(versions['new']['stations'][key]):
            definition.update(defaultLabel='Все вместе', options={'Старая':make('old'), 'Новая':make('new')})
        stations.append(definition)
    if not tracks:
        raise ValueError('Сначала запустите 2 Build M4A.command')
    save(DEST/'rpf_radio.json', dict(version=1, title='Grand Theft Auto IV',
         timeZone='America/New_York', stations=stations, tracks=tracks, lists=lists))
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
