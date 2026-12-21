"""Kesintiye dayanıklı dosya yazma ve kullanıcıya bağlı Windows anahtar koruması."""
import base64
import ctypes as ct
import json
import logging
import os
from contextlib import contextmanager
from tempfile import NamedTemporaryFile


@contextmanager
def atomic_text(path):
    with NamedTemporaryFile('w', dir=os.path.dirname(path), encoding='utf-8', newline='', delete=False) as f:
        tmp = f.name
        try:
            yield f
            f.flush()
            os.fsync(f.fileno())
            f.close()
            os.replace(tmp, path)
        finally:
            f.close()
            if os.path.exists(tmp):
                os.unlink(tmp)


def write_json(path, obj):
    with atomic_text(path) as f:
        json.dump(obj, f, ensure_ascii=False)


class Blob(ct.Structure):
    _fields_ = [('size', ct.c_uint32), ('ptr', ct.c_void_p)]


def _dpapi(data, decrypt=False):
    buf = ct.create_string_buffer(data)
    src, dst = Blob(len(data), ct.addressof(buf)), Blob()
    dll = ct.WinDLL('crypt32', use_last_error=True)
    fn = dll.CryptUnprotectData if decrypt else dll.CryptProtectData
    if not fn(ct.byref(src), None, None, None, None, 1, ct.byref(dst)):
        raise ct.WinError(ct.get_last_error())
    try:
        return ct.string_at(dst.ptr, dst.size)
    finally:
        ct.windll.kernel32.LocalFree(ct.c_void_p(dst.ptr))


def save_settings(path, values):
    stored = values.copy()
    key = stored.pop('api', None)
    if key:
        stored['api_dpapi'] = base64.b64encode(_dpapi(key.encode())).decode('ascii')
    elif key == '':
        stored.pop('api_dpapi', None)
    write_json(path, stored)


def read_settings(path):
    try:
        with open(path, encoding='utf-8') as f:
            values = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(values, dict):
        raise ValueError('Geçersiz ayar dosyası')
    if 'api' in values and not isinstance(values['api'], str):
        raise ValueError('API anahtarı geçersiz')
    if 'api' in values:
        try:
            save_settings(path, values)
        except OSError:
            logging.exception('Eski API anahtarı korumalı depoya taşınamadı')
    elif 'api_dpapi' in values:
        try:
            values['api'] = _dpapi(base64.b64decode(values['api_dpapi'], validate=True), True).decode()
        except (ValueError, TypeError, OSError):
            logging.warning('API anahtarı çözülemedi. Hesap sekmesinde yeniden girin.')
    return values
