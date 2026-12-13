"""Bind the reference broadcast graphs to the locally extracted edition pools."""
from copy import deepcopy
from pathlib import Path


def playlist(template, station, edition, version, lists, tracks, banks):
    graph = deepcopy(template['graph'])
    population = version['stations'][station.upper()]
    music = version['music'][station.upper()]

    def members(key):
        if key in ('news', 'weather', 'adverts'):
            return version['stations']['RADIO_'+key.upper()]
        suffix = key.removeprefix(station+'_')
        if suffix == 'track':
            return music
        if suffix.startswith('song_'):
            return [p for p in music if Path(p).stem.lower() == suffix.removeprefix('song_')]
        prefix = {'id':'id_', 'mono_solo':'solo_', 'to_adverts':'to_ad_'}.get(
            suffix, suffix.removeprefix('time_')+'_')
        if suffix == 'intro':
            return [p for p in population if banks[p] == 'INTRO']
        return [p for p in population if Path(p).stem.lower().startswith(prefix)]

    for fragment in graph['fragments'].values():
        for node in [fragment, *fragment.get('overlays', [])]:
            keys = []
            for key in node.get('lists', []):
                values = [p for p in members(key) if p in tracks]
                label = edition+'/'+key
                lists[label] = values
                keys.append(label)
            node['lists'] = keys
        if not any(lists[key] for key in fragment['lists']):
            raise ValueError(f'Empty broadcast fragment: {station}/{edition}/{fragment["lists"]}')
    return dict(graph=graph)
