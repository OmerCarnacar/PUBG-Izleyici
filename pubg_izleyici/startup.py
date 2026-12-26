# Başlangıç programları: listele, açılışı ne kadar yavaşlattığını tahmin et, kapat / aç.
# Görev Yöneticisi'nin yöntemiyle aynı (StartupApproved): program silinmez, istenince geri açılır.
import glob
import json
import os
import re
import struct
import subprocess
import time
import winreg

import psutil

from .config import DATA, NOWIN
from .winutil import ps, psq

HKLM, HKCU = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER
RUN = r'Software\Microsoft\Windows\CurrentVersion\Run'
RUN32 = r'Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run'
APPROVED = r'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved'
APPX = r'Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData'
USER_DIR = os.path.join(os.environ.get('APPDATA', ''), r'Microsoft\Windows\Start Menu\Programs\Startup')
COMMON_DIR = os.path.join(os.environ.get('PROGRAMDATA', ''), r'Microsoft\Windows\Start Menu\Programs\StartUp')
RESULT = os.path.join(DATA, 'baslangic_sonuc.json')

# (desen, öneri, tür, neden). öneri: kapat / iste (isteğe bağlı) / dokunma. Sıra önemli: ilk eşleşen kazanır.
KNOWN = [
    (r'PUBG_Izleyici|PUBGIzleyici', 'dokunma', 'PUBG İzleyici', 'Bu program.'),
    (r'SecurityHealth|Windows Defender|MsMpEng', 'dokunma', 'Windows Güvenliği', 'Virüs korumasının simgesi. Kapatma.'),
    (r'RtkAud|Realtek|Nahimic|SonicStudio|Dolby', 'dokunma', 'Ses sürücüsü', 'Ses sürücüsünün parçası. Kapatırsan ses ayarların uygulanmayabilir.'),
    (r'LGHUB|lghub|Razer|Synapse|ngenuity|HyperX|SteelSeries|iCUE|Corsair|Armoury|P508PowerAgent|ledcontrol|AsusMouseAgent|'
     r'NoiseCancelingEngine|Wooting|Glorious|Zowie',
     'dokunma', 'Fare / kulaklık / RGB', 'Fare DPI\'sini, tuşları ve kulaklık ayarlarını uygular. Kapatırsan ayarların gelmeyebilir.'),
    (r'StartDVR|RSServCmd', 'kapat', 'AMD kayıt (ReLive)', 'AMD\'nin anlık kayıt hizmeti. Oyun kaydı almıyorsan gereksiz, arka planda çalışır.'),
    (r'AUEPMaster|StartAUEP|Performance Profile Client', 'kapat', 'AMD kullanım verisi', 'AMD\'ye kullanım verisi gönderir. Gerekli değil.'),
    (r'CNext|cncmd|RadeonSoftware|NVIDIA|nvcontainer', 'dokunma', 'Ekran kartı yazılımı', 'Ekran kartı ayarları ve profilleri.'),
    (r'AMDNoiseSuppression', 'iste', 'AMD gürültü engelleme', 'Mikrofonda AMD gürültü engellemeyi kullanıyorsan açık kalsın, kullanmıyorsan kapat.'),
    (r'autoupdate|Autoupdate|Update\.exe|updater', 'iste', 'Otomatik güncelleme', 'Programı güncel tutar, hafiftir.'),
    (r'steam\.exe', 'iste', 'Steam', 'Açılışta güncelleme denetler, açılışı birkaç saniye uzatır. PUBG\'yi açınca kendisi de başlar.'),
    (r'opera|chrome\.exe|msedge|firefox|brave|vivaldi|browser_assistant', 'kapat', 'Tarayıcı',
     'Tarayıcı açılışta gizlice başlar ve RAM kullanır. Gerekince açarsın.'),
    (r'VirtualCloneDrive|VCDDaemon|DAEMON', 'kapat', 'Sanal sürücü', 'Sanal CD sürücüsü. Kullanmıyorsan gereksiz.'),
    (r'\bOneDrive', 'kapat', 'OneDrive', 'Dosyaları arka planda eşitler: disk ve internet kullanır, oyunda takılma yapabilir.'),
    (r'MuMu|Nox|BlueStacks|LDPlayer|MEmu', 'kapat', 'Android emülatörü', 'Ağır bir program; açılışta başlamasına gerek yok.'),
    (r'WARP|Cloudflare|OpenVPN|NordVPN|ProtonVPN|Surfshark|ExpressVPN|Hotspot', 'kapat', 'VPN',
     'VPN açık kalırsa oyunda ping artar. Gerekince elle aç.'),
    (r'Teams|Spotify|WhatsApp|Discord|Canva|TradingView|Codex|Claude|Slack|Zoom|Skype|Telegram|Notion|Figma|EpicGames|EADesktop|'
     r'Origin|Ubisoft|Battle\.net|Riot|GalaxyClient|Adobe|CCXProcess|Creative Cloud|Dropbox|GoogleDrive|iCloud|Messenger|Viber',
     'kapat', 'Uygulama', 'Açılışta başlamasına gerek yok, gerekince açarsın. Açılışı yavaşlatır, RAM kullanır.'),
    (r'GamingApp|XboxApp|Xbox\.App', 'kapat', 'Xbox uygulaması', 'PUBG için gerekmez.'),
    (r'JetBrains|Toolbox|Docker|Ollama|WindowsTerminal|StartTerminalOnLogin|Postman|vscode', 'kapat', 'Geliştirici aracı',
     'Açılışta başlamasına gerek yok, gerekince açarsın.'),
    (r'InfoHub|DriverHub|SamsungMagician|Magician|AcPowerNotification|MyASUS|LiveUpdate|Lenovo|Dell|HPSupport',
     'kapat', 'Üretici aracı', 'Bilgi / güncelleme aracı. Açılışta gerekmez, istediğinde elle açarsın.'),
]
HEAVY = r'Teams|Spotify|WhatsApp|Discord|Codex|Claude|Xbox|GamingApp|TradingView|steam\.exe|OneDrive|opera|msedge|chrome|MuMu|Canva|EpicGames|EADesktop'
APPX_NAMES = {'MSTeams': 'Teams', 'SpotifyMusic': 'Spotify', 'GamingApp': 'Xbox', 'WindowsTerminal': 'Windows Terminal',
              'WhatsAppDesktop': 'WhatsApp', 'ASUSPCAssistant': 'ASUS PC Assistant'}


def _advice(text):
    for pat, adv, kind, why in KNOWN:
        if re.search(pat, text, re.I):
            return adv, kind, why
    return 'iste', 'Bilinmiyor', 'Ne olduğunu biliyorsan ve açılışta gerekmiyorsa kapatabilirsin.'


def _exe(cmd):
    cmd = os.path.expandvars((cmd or '').strip())
    m = re.match(r'"([^"]+)"', cmd) or re.match(r'(.+?\.exe)\b', cmd, re.I)
    return m.group(1) if m else cmd.split(' ')[0]


def _impact(exe):
    """Açılışa etkisi (tahmini): Electron/Chromium tabanlılar ve büyük programlar Yüksek."""
    try:
        d = os.path.dirname(exe)
        if any(os.path.exists(os.path.join(p, 'resources', 'app.asar')) for p in (d, os.path.dirname(d))):
            return 'Yüksek'
        if glob.glob(os.path.join(d, '*_elf.dll')) or os.path.exists(os.path.join(d, 'libcef.dll')):
            return 'Yüksek'
        sz = os.path.getsize(exe) / 1e6
        return 'Yüksek' if sz > 60 else ('Orta' if sz > 8 else 'Düşük')
    except OSError:
        return 'Orta'


def _approved(root, sub, name):
    """True: açık, False: kapalı (Görev Yöneticisi'nde 'Devre dışı')."""
    try:
        with winreg.OpenKey(root, APPROVED + '\\' + sub) as k:
            v = winreg.QueryValueEx(k, name)[0]
        return not (v and v[0] & 1)
    except OSError:
        return True


def _values(root, path):
    out = []
    try:
        with winreg.OpenKey(root, path) as k:
            i = 0
            while True:
                try:
                    n, v, _ = winreg.EnumValue(k, i)
                except OSError:
                    break
                if n and isinstance(v, str):
                    out.append((n, v))
                i += 1
    except OSError:
        pass
    return out


def _ram():
    mem = {}
    for p in psutil.process_iter(['name', 'memory_info']):
        try:
            n = (p.info['name'] or '').lower()
            mem[n] = mem.get(n, 0) + p.info['memory_info'].rss
        except Exception:
            pass
    return mem


def list_startup():
    items = []
    for root, path, sub, scope in ((HKCU, RUN, 'Run', 'Kullanıcı'), (HKLM, RUN, 'Run', 'Tüm kullanıcılar'),
                                   (HKLM, RUN32, 'Run32', 'Tüm kullanıcılar')):
        for n, cmd in _values(root, path):
            items.append({'id': f'run|{root == HKLM}|{sub}|{n}', 'name': n, 'cmd': cmd, 'exe': _exe(cmd), 'kind': 'run',
                          'root': 'HKLM' if root == HKLM else 'HKCU', 'sub': sub, 'key': n, 'scope': scope,
                          'admin': root == HKLM, 'on': _approved(root, sub, n)})
    for d, root in ((USER_DIR, HKCU), (COMMON_DIR, HKLM)):
        try:
            files = [f for f in os.listdir(d) if f.lower() != 'desktop.ini']
        except OSError:
            files = []
        for f in files:
            items.append({'id': f'folder|{root == HKLM}|{f}', 'name': os.path.splitext(f)[0], 'cmd': os.path.join(d, f),
                          'exe': os.path.join(d, f), 'kind': 'folder', 'root': 'HKLM' if root == HKLM else 'HKCU',
                          'sub': 'StartupFolder', 'key': f, 'scope': 'Başlangıç klasörü', 'admin': root == HKLM,
                          'on': _approved(root, 'StartupFolder', f)})
    try:
        with winreg.OpenKey(HKCU, APPX) as k:
            i = 0
            while True:
                try:
                    pkg = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(k, pkg) as pk:
                        j = 0
                        while True:
                            try:
                                tid = winreg.EnumKey(pk, j)
                            except OSError:
                                break
                            j += 1
                            try:
                                with winreg.OpenKey(pk, tid) as tk_:
                                    st = winreg.QueryValueEx(tk_, 'State')[0]
                            except OSError:
                                continue
                            nm = pkg.split('_')[0].split('.')[-1]
                            nm = APPX_NAMES.get(nm, nm)
                            items.append({'id': f'appx|{pkg}|{tid}', 'name': nm, 'cmd': f'{pkg} ({tid})', 'exe': '', 'kind': 'appx',
                                          'pkg': pkg, 'key': tid, 'scope': 'Mağaza uygulaması', 'admin': False,
                                          'on': st in (2, 4, 5)})
                except OSError:
                    pass
    except OSError:
        pass
    raw = ps(r"""Get-ScheduledTask | ? { $_.TaskPath -notlike '\Microsoft\*' -and ($_.Triggers | ? { $_.CimClass.CimClassName -match 'Logon|Boot' }) } |
% { @{p=$_.TaskPath; n=$_.TaskName; e=(($_.Actions | select -First 1).Execute); s="$($_.State)"} } | ConvertTo-Json -Compress""", timeout=30)
    try:
        tasks = json.loads(raw or '[]')
        tasks = [tasks] if isinstance(tasks, dict) else tasks
    except ValueError:
        tasks = []
    for t in tasks:
        n = t.get('n') or ''
        items.append({'id': f"task|{t.get('p')}{n}", 'name': re.sub(r'[-_ ]?S-1-5-[\d-]+$|\s\d{6,}$', '', n), 'cmd': t.get('e') or '',
                      'exe': _exe(t.get('e') or ''), 'kind': 'task', 'tpath': t.get('p'), 'key': n, 'scope': 'Zamanlanmış görev',
                      'admin': True, 'on': t.get('s') != 'Disabled'})
    mem = _ram()
    for it in items:
        it['adv'], it['type'], it['why'] = _advice(f"{it['name']} {it['cmd']}")
        if re.search(HEAVY, f"{it['name']} {it['cmd']}", re.I):
            it['impact'] = 'Yüksek'
        elif it['kind'] == 'appx':
            it['impact'] = 'Orta'
        elif it['kind'] == 'folder' and it['exe'].lower().endswith('.lnk'):
            it['impact'] = 'Orta'
        else:
            it['impact'] = _impact(it['exe'])
        it['ram'] = mem.get(os.path.basename(it['exe']).lower(), 0) // (1024 * 1024) if it['exe'] else 0
    order = {'kapat': 0, 'iste': 1, 'dokunma': 2}
    imp = {'Yüksek': 0, 'Orta': 1, 'Düşük': 2}
    items.sort(key=lambda x: (not x['on'], order[x['adv']], imp[x['impact']], x['name'].lower()))
    return items


def _blob(enable):
    if enable:
        return bytes([2] + [0] * 11)
    ft = int((time.time() + 11644473600) * 1e7)
    return bytes([3, 0, 0, 0]) + struct.pack('<Q', ft)


def set_startup(changes):
    """changes: [(öğe, aç_mı)]. Yönetici gerektirmeyenleri hemen yapar, gerekenler için tek bir UAC ister."""
    msgs, admin = [], []
    for it, en in changes:
        word = 'açıldı' if en else 'kapatıldı'
        try:
            if it['admin']:
                admin.append((it, en)); continue
            if it['kind'] in ('run', 'folder'):
                with winreg.CreateKeyEx(HKCU, APPROVED + '\\' + it['sub'], 0, winreg.KEY_SET_VALUE) as k:
                    winreg.SetValueEx(k, it['key'], 0, winreg.REG_BINARY, _blob(en))
            elif it['kind'] == 'appx':
                with winreg.OpenKey(HKCU, rf"{APPX}\{it['pkg']}\{it['key']}", 0, winreg.KEY_SET_VALUE) as k:
                    winreg.SetValueEx(k, 'State', 0, winreg.REG_DWORD, 2 if en else 1)
            msgs.append(f"{it['name']} {word}")
        except OSError as e:
            msgs.append(f"{it['name']}: yapılamadı ({e})")
    if admin:
        lines = ['$ErrorActionPreference="SilentlyContinue"', '$m=@()']
        for it, en in admin:
            nm = it['name'].replace("'", "''")
            word = 'açıldı' if en else 'kapatıldı'
            if it['kind'] == 'task':
                cmd = 'Enable-ScheduledTask' if en else 'Disable-ScheduledTask'
                tp, tn = it['tpath'].replace("'", "''"), it['key'].replace("'", "''")
                lines.append(f"{cmd} -TaskPath '{tp}' -TaskName '{tn}' | Out-Null; if($?){{$m+='{nm} {word}'}}else{{$m+='{nm}: yapılamadı'}}")
            else:
                b = ','.join(str(x) for x in _blob(en))
                key, val = f"HKLM:\\{APPROVED}\\{it['sub']}", it['key'].replace("'", "''")
                lines.append(f"if(-not (Test-Path '{key}')){{New-Item '{key}' -Force | Out-Null}}; "
                             f"Set-ItemProperty '{key}' -Name '{val}' -Value ([byte[]]({b})) -Type Binary; "
                             f"if($?){{$m+='{nm} {word}'}}else{{$m+='{nm}: yapılamadı'}}")
        lines.append(f"$m | ConvertTo-Json | Out-File -FilePath '{psq(RESULT)}' -Encoding utf8")
        os.makedirs(DATA, exist_ok=True)
        path = os.path.join(DATA, 'baslangic.ps1')
        with open(path, 'w', encoding='utf-8-sig') as f:
            f.write('\n'.join(lines))
        try:
            os.remove(RESULT)
        except OSError:
            pass
        r = subprocess.run(['powershell.exe', '-NoProfile', '-Command',
                            "try { Start-Process powershell.exe -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "
                            f"'-NoProfile','-ExecutionPolicy','Bypass','-File','\"{psq(path)}\"' -ErrorAction Stop; 'ok' }} catch {{ 'iptal' }}"],
                           capture_output=True, text=True, encoding='utf-8', errors='ignore', timeout=300, creationflags=NOWIN)
        if 'iptal' in (r.stdout or ''):
            msgs.append(f'{len(admin)} öğe için yönetici izni verilmedi, onlara dokunulmadı.')
        else:
            try:
                with open(RESULT, encoding='utf-8-sig') as f:
                    res = json.load(f)
                msgs += [res] if isinstance(res, str) else list(res)
            except (OSError, ValueError):
                msgs.append('Yönetici gerektiren öğeler uygulanamadı.')
    return msgs
