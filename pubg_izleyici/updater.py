# Otomatik güncelleme (GitHub Releases)
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request, urllib.parse, urllib.error
from .config import DATA, REPO, VERSION

def vtuple(v):
    return tuple(int(x) for x in re.findall(r'\d+', v)[:3]) or (0,)


def check_update():
    req = urllib.request.Request(f'https://api.github.com/repos/{REPO}/releases/latest',
                                 headers={'User-Agent': 'PUBG-Izleyici', 'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=15) as r:
        rel = json.load(r)
    ver = rel.get('tag_name', '').lstrip('vV')
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', ver) or vtuple(ver) <= vtuple(VERSION):
        return None
    asset = next((a for a in rel.get('assets', []) if a['name'].lower() == 'pubg_izleyici.exe'), None)
    if not asset:
        return None
    return {'ver': ver, 'notes': rel.get('body') or '', 'url': asset['browser_download_url'], 'size': asset.get('size', 0),
            'digest': asset.get('digest') or ''}


def expected_hash(info):
    digest = info.get('digest') or ''
    if not re.fullmatch(r'sha256:[a-fA-F0-9]{64}', digest):
        raise ValueError('Geçerli SHA-256 bilgisi bulunamadı')
    return digest[7:].lower()


def download_update(info, progress=None):
    digest = expected_hash(info)
    dst = os.path.join(DATA, f"PUBG_Izleyici_{info['ver']}.exe")
    tmp = dst + '.part'
    req = urllib.request.Request(info['url'], headers={'User-Agent': 'PUBG-Izleyici'})
    sha = hashlib.sha256()
    total, done, last = info.get('size') or 0, 0, -1
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, 'wb') as f:
            while chunk := r.read(262144):
                f.write(chunk)
                sha.update(chunk)
                done += len(chunk)
                if progress and total and int(done * 100 / total) != last:
                    last = int(done * 100 / total)
                    progress(done / total)
        if total and done != total:
            raise IOError('İndirme eksik')
        if sha.hexdigest() != digest:
            raise IOError('SHA-256 uyuşmuyor')
        os.replace(tmp, dst)
        return dst
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def install_update(new_exe, info):
    """Kurulum dizininde doğrula. Başlatma başarısızsa eski sürüme dön."""
    exe = sys.executable
    old, stage = exe + '.old', exe + '.new'
    try:
        shutil.copy2(new_exe, stage)
        with open(stage, 'rb') as f:
            if hashlib.file_digest(f, 'sha256').hexdigest() != expected_hash(info):
                raise IOError('Kurulum dosyası değişmiş. Güncellemeyi tekrar indir.')
        os.replace(exe, old)
        try:
            os.replace(stage, exe)
            env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1')
            subprocess.Popen([exe], cwd=os.path.dirname(exe), env=env, close_fds=True)
        except Exception:
            os.replace(old, exe)
            raise
    finally:
        if os.path.exists(stage):
            os.remove(stage)
