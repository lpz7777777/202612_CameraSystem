"""Load verified Studio Link downloads locally. No USB session is opened."""
from datetime import datetime
import json
from pathlib import Path
import re

import link_client as link


FILES = {name: item for item, name in link.logs()}
STAMP = re.compile(r'[0-9]{8}-[0-9]{6}-[0-9]{6}')


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('重复清单项')
    return result


def _read(path, limit):
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > limit:
        raise ValueError('快照文件异常')
    with path.open('rb') as fp:
        data = fp.read(limit + 1)
    if len(data) > limit:
        raise ValueError('文件超长')
    return data


def _snapshot(folder):
    stamp = datetime.strptime(folder.name, '%Y%m%d-%H%M%S-%f')
    meta = json.loads(_read(folder / 'manifest.json', 64 * 1024),
                      object_pairs_hook=_unique)
    if (not isinstance(meta, dict) or meta.get('format') != 'SLK1' or
            meta.get('kind') != 'logs' or meta.get('model') != 700115):
        raise ValueError('日志清单类型不符')
    index = meta.get('sha256')
    if not isinstance(index, dict) or not index.keys() <= FILES.keys():
        raise ValueError('日志清单无效')
    if any((folder / name).exists() for name in FILES.keys() - index.keys()):
        raise ValueError('日志清单缺少文件')
    # Never parse a partial download, even if the S28 segments alone are intact.
    rows = []
    segment = 0
    for name in sorted(index, key=FILES.get):
        item = FILES[name]
        data = _read(folder / name, 256 * 1024 if item <= 8 else link.MAX)
        if link.sha(data).hex() != index[name]:
            raise ValueError('日志校验失败')
        if item <= 8:
            segment += 1
            if segment != item or not data:
                raise ValueError('显影记录分段不完整')
            rows.extend(link.parse_rows(data))
    if not rows:
        raise ValueError('没有显影记录')
    return dict(rows=rows, path=str(folder), feed='archive',
                message=f'本地下载记录 · {stamp:%Y-%m-%d %H:%M:%S} · 已校验 {len(index)} 份文件')


def latest(directory=None):
    """Choose by download timestamp, never by mutable NTFS modification time."""
    try:
        root = Path(directory if directory is not None else link.HOME / 'logs').resolve()
        folders = sorted((p for p in root.iterdir() if STAMP.fullmatch(p.name)),
                         reverse=True)
    except (OSError, RuntimeError):
        folders = []
    for skipped, folder in enumerate(folders):
        try:
            result = _snapshot(folder)
        except (OSError, RuntimeError, ValueError, TypeError):
            continue
        if skipped:
            result['message'] += f' · 已跳过 {skipped} 份不可用的下载'
        return result
    # Keep the S29.1 fixture and CLI contract independent of later downloads.
    result = link.control('offline')
    result['feed'] = 'sample'
    result['message'] += ' · 暂无可用的本地下载记录'
    return result
