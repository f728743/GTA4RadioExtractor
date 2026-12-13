"""Plan the installed BAT profiles against the available radio archives."""
import hashlib
import json
import struct
from pathlib import Path
from copy_source import SOURCE
from run import OUT, joaat
from versions import categories, station_advert_categories


def signature(row, stream):
    digest = row['sha256']
    with (OUT/'banks'/digest[:2]/(digest+'.ivaud')).open('rb') as bank:
        header = bank.read(28)
        count = struct.unpack_from('<I', header, 16)[0]
        if not count:
            return digest
        table = struct.unpack_from('<Q', header)[0]
        bank.seek(table + 16*(stream['subsong']-1))
        offset = struct.unpack('<Q', bank.read(8))[0]
        bank.seek(table + 16*count + offset)
        info = bank.read(32)
        start, _, size = struct.unpack_from('<QII', info)
        bank.seek(struct.unpack_from('<I', header, 24)[0] + start)
        return hashlib.sha256(info[16:32]+bank.read(size)).hexdigest()


def plan(archive_tracks):
    profiles = json.loads((OUT/'profiles.json').read_text())
    manifest = {}
    tracks = {}
    old_paths = {}
    for version, bat in [('old','Downgraded Stations with Old Vladivostok FM'),
                         ('new','Modern Stations with New Vladivostok FM')]:
        profile = profiles[bat]
        game = profile['pc/audio/config/game.dat16']
        sounds = profile['pc/audio/config/sounds.dat15']
        rules = categories(SOURCE/game, SOURCE/sounds)
        if version == 'old':
            old_rules = rules
            other = profiles['Modern Stations with New Vladivostok FM']
            modern_rules = categories(SOURCE/other['pc/audio/config/game.dat16'],
                                      SOURCE/other['pc/audio/config/sounds.dat15'])
        music = {}
        archives = {}
        playlists = {}
        for dest, src in sorted(profile.items()):
            folder = Path(dest).with_suffix('')
            station = folder.name.upper()
            if folder.parent.as_posix() != 'pc/audio/sfx' or not station.startswith('RADIO_') or not dest.endswith('.rpf'):
                continue
            category = station+'_MUSIC'
            old_music = set(old_rules.get(category, []))
            new_only = set(modern_rules.get(category, [])) - old_music
            newer_banks = {joaat(s[len(station)+1:]) for s in new_only if s.startswith(station+'_')}
            rows = json.loads((OUT/'archives'/(src+'.json')).read_text())
            members = []
            bank_paths = {}
            for row, stream, filename in archive_tracks(rows):
                if version == 'old' and int(row['hash'],16) in newer_banks:
                    continue
                identity = (dest,row['hash'],stream['hash'],signature(row,stream))
                path = old_paths.get(identity)
                if path is None:
                    path = folder/filename if version=='old' else Path('update')/folder/filename
                if version=='old':
                    old_paths[identity] = path
                members.append(path.as_posix())
                bank_paths.setdefault(int(row['hash'],16), []).append(path.as_posix())
                tracks.setdefault(path,(row,stream,Path(src)/filename))
            music[station] = [
                path for sound in rules.get(category, []) if sound.startswith(station+'_')
                for path in bank_paths.get(joaat(sound[len(station)+1:]), [])
            ]
            archives[dest] = src
            playlists[station] = members
        adverts = {}
        for station, groups in station_advert_categories(SOURCE/game, rules).items():
            identifiers = {sound for group in groups for sound in rules[group]}
            adverts[station] = [path for path in playlists['RADIO_ADVERTS']
                               if 'RADIO_ADVERTS_' + Path(path).stem.upper() in identifiers]
        manifest[version] = dict(profile=bat,game=game,sounds=sounds,archives=archives,
                                 categories=rules,stations=playlists,music=music,adverts=adverts)
    manifest['all'] = {}
    for field in ('stations','music','adverts'):
        old = manifest['old'][field]
        new = manifest['new'][field]
        manifest['all'][field] = {
            station: list(dict.fromkeys(old.get(station, []) + new.get(station, [])))
            for station in sorted(set(old) | set(new))
        }
    return tracks, manifest
