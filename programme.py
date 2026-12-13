"""Bind the reference broadcast graphs to the locally extracted edition pools."""
from copy import deepcopy
from pathlib import Path


def playlist(template, station, edition, version, lists, tracks, banks):
    graph = deepcopy(template['graph'])
    if station == 'radio_lazlow':
        # Lazlow announces a break at each ending. Put a block at the end of
        # the four-part rotation; the shorter internal breaks use station IDs.
        fragments = graph['fragments']
        show = fragments['music_04']
        for spot in range(3, 0, -1):
            name = f'break_{spot}'
            fragments[name] = dict(lists=['adverts'], category='advert', next=show['next'])
            show['next'] = [dict(to=name)]
    apply_cadence(graph['fragments'])
    population = version['stations'][station.upper()]
    music = version['music'][station.upper()]

    def members(key):
        if key == 'adverts':
            return version['adverts'][station.upper()]
        if key in ('news', 'weather'):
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
                label = edition+'/'+(station+'_adverts' if key == 'adverts' else key)
                lists[label] = values
                keys.append(label)
            node['lists'] = keys
        if not any(lists[key] for key in fragment['lists']):
            raise ValueError(f'Empty broadcast fragment: {station}/{edition}/{fragment["lists"]}')
    return dict(graph=graph)


def apply_cadence(fragments):
    """Editorial intervals from TODO.md, applied only to supported station formats."""
    if 'music' not in fragments or 'djsolo' not in fragments:
        return
    music = fragments['music']
    ordinary = [edge for edge in music['next'] if edge['to'] in ('music', 'djsolo')]
    ident_gate = dict(count='music', resetAt='ident')
    if 'adverts' not in fragments:
        music['next'] = [
            dict(to='ident', gate=dict(ident_gate, minimum=5)),
            dict(to='ident', probability=0.25, gate=dict(ident_gate, minimum=2, maximum=4)),
            *ordinary,
        ]
        return
    # GTA VI's common music-station rule exits after three spots. Adopt it
    # as an editorial setting where IV supplies a separate advertising pool.
    fragments['adverts']['next'] = [
        dict(to='adverts', gate=dict(count='adverts', maximum=2)),
        dict(to='ident', probability=0.2), dict(to='music'),
    ]
    weather_cues = [rule for rule in music['overlays'] if rule.get('before') == 'weather']
    music['overlays'] = [rule for rule in music['overlays'] if rule not in weather_cues]
    if weather_cues:
        # Keep announcers clear of the spoken news: use the weather cue as a standalone clip.
        fragments['weather_cue'] = dict(lists=weather_cues[0]['lists'], next=[dict(to='weather')])
    fragments['djsolo']['next'] = [dict(to='music')]
    fragments['news']['next'] = [dict(to='weather_cue' if weather_cues else 'weather', probability=0.25), dict(to='music')]
    music['next'] = [
        dict(to='news', probability=0.70, gate=dict(hourWindowMinutes=10)),
        dict(to='adverts', probability=0.60, gate=dict(sinceEnd=['adverts'], minSeconds=1440)),
        dict(to='adverts', probability=0.25, gate=dict(sinceEnd=['adverts'], minSeconds=1200, maxSeconds=1440)),
        *ordinary,
    ]
