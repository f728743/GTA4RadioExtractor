"""Radio track-category records and their sound names in GTA IV PC DAT files."""
import struct
from run import joaat


def records(path):
    data = path.read_bytes()
    size = struct.unpack_from('<I', data, 4)[0]
    index = 8 + size
    name_table_size = struct.unpack_from('<I', data, index)[0]
    index += 4 + name_table_size
    count = struct.unpack_from('<I', data, index)[0]
    index += 8
    for _ in range(count):
        length = data[index]
        name = data[index+1:index+1+length].decode('latin1')
        index += length + 1
        offset, length = struct.unpack_from('<II', data, index)
        index += 8
        yield name, data[8+offset:8+offset+length]


def categories(game, sounds):
    names = {joaat(name): name for name, _ in records(sounds)}
    result = {}
    for name, data in records(game):
        if not name.startswith('RADIO_') or data[:1] != b'\x0c':
            continue
        count = data[63]
        if len(data) != 64 + count*8:
            continue
        result[name] = [names.get(key, f'0x{key:08X}')
                        for _, key in struct.iter_unpack('<II', data[64:])]
    return result


def station_advert_categories(game, rules):
    groups = {joaat(name): name for name in rules if name.startswith('RADIO_STATION_ADVERTS_')}
    stations = {}
    for name, data in records(game):
        if data[:1] != b'\x0b' or not name.startswith('RADIO_STATION_'):
            continue
        count_offset = 30 + data[29]
        references = data[count_offset+1:]
        if len(references) != 4 * data[count_offset]:
            raise ValueError(f'Invalid category references in {name}')
        station = name.replace('RADIO_STATION_', 'RADIO_', 1)
        stations[station] = [groups[key] for key, in struct.iter_unpack('<I', references) if key in groups]
    return stations
