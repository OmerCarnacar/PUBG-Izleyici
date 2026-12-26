# Windows oyun optimizasyonu: kontrol ve (yönetici izniyle) uygulama.
# Oyuna dokunmaz; sadece Windows ayarları. Uygulamadan önce geri yükleme noktası oluşturur.
import glob
import json
import os
import re
import subprocess
import time
import winreg

from .config import DATA, NOWIN
from .winutil import powercfg, ps, psq, reg

HKLM, HKCU = winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER
TELEMETRY = ('DiagTrack', 'dmwappushservice')
SERVICES = {'MapsBroker': 'Çevrimdışı haritalar', 'RetailDemo': 'Mağaza demo modu', 'Fax': 'Faks',
            'RemoteRegistry': 'Uzaktan kayıt defteri', 'WMPNetworkSvc': 'Media Player ağ paylaşımı', 'lfsvc': 'Konum'}
APPS = {'Microsoft.BingNews': 'Haberler', 'Microsoft.BingWeather': 'Hava Durumu', 'Microsoft.GetHelp': 'Yardım Al',
        'Microsoft.Getstarted': 'İpuçları', 'Microsoft.MicrosoftSolitaireCollection': 'Solitaire',
        'Microsoft.WindowsFeedbackHub': 'Geri Bildirim', 'Clipchamp.Clipchamp': 'Clipchamp', 'Microsoft.People': 'Kişiler',
        'Microsoft.WindowsMaps': 'Haritalar', 'Microsoft.MicrosoftOfficeHub': 'Office tanıtım', 'MicrosoftTeams': 'Teams (eski)'}
IFEO = r'SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\TslGame.exe\PerfOptions'
USB = ('2a737441-1930-4402-8d77-b2bebba308a3', '48e6b7a6-50f5-4782-a5d4-53bb8f07e226')
PCIE = ('501a4d13-42af-4429-9fd1-a8218c268e20', 'ee12f906-d277-404b-b6da-e5fa1a576df5')
CRASHES = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'TslGame', 'Saved', 'Crashes')
RESULT = os.path.join(DATA, 'windows_sonuc.json')


def _svc_disabled(name):
    v = reg(HKLM, rf'SYSTEM\CurrentControlSet\Services\{name}', 'Start')
    return v is None or v == 4  # hizmet yoksa sorun yok


def _power_ac(sub, setting):
    """Etkin güç planında prizdeyken (AC) değer; okunamazsa None."""
    vals = re.findall(r':\s*0x([0-9a-fA-F]+)\s*$', powercfg('/q', 'SCHEME_CURRENT', sub, setting), re.M)
    return int(vals[-2], 16) if len(vals) >= 2 else None


def _extra():
    """Tek PowerShell çağrısıyla: kalan gereksiz uygulamalar, ağ kartı tasarrufu, ekran kartları."""
    names = ','.join(f"'{a}'" for a in APPS)
    out = ps(f"""$o=@{{}}
$o.apps=@(Get-AppxPackage -Name {names} -ErrorAction SilentlyContinue | % Name | Select-Object -Unique)
$o.eee=@(Get-NetAdapter -Physical -ErrorAction SilentlyContinue | % {{ Get-NetAdapterAdvancedProperty -Name $_.Name -RegistryKeyword '*EEE','EnableGreenEthernet' -ErrorAction SilentlyContinue }} | ? {{ $_.RegistryValue -and "$($_.RegistryValue[0])" -ne '0' }} | % {{ "$($_.Name)" }} | Select-Object -Unique)
$o.gpu=@(Get-CimInstance Win32_VideoController | % {{ @{{n=$_.Name; v=$_.DriverVersion; d=$_.DriverDate.ToString('dd.MM.yyyy')}} }})
$o | ConvertTo-Json -Depth 4 -Compress""", timeout=40)
    try:
        return json.loads(out or '{}')
    except ValueError:
        return {}


def _amd_crashes(days=30):
    """Son günlerde PUBG'nin ekran kartı sürücüsünde çöktüğü sayısı."""
    n, since = 0, time.time() - days * 86400
    for x in glob.glob(os.path.join(CRASHES, '*', 'CrashContext.runtime-xml')):
        try:
            if os.path.getmtime(x) < since:
                continue
            with open(x, encoding='utf-8', errors='ignore') as f:
                cs = re.search(r'<CallStack>([\s\S]*?)</CallStack>', f.read())
            if cs and re.search(r'amdx|atidx|atiu|nvwgf|nvd3d|igd', cs.group(1), re.I):
                n += 1
        except OSError:
            pass
    return n


def check_windows():
    """(durum, ad, şu an, öneri, neden) satırları; Ayar Kontrolü'nde 'WINDOWS OPTİMİZASYONU' grubu."""
    out = []
    on = [s for s in TELEMETRY if not _svc_disabled(s)]
    tel = reg(HKLM, r'SOFTWARE\Policies\Microsoft\Windows\DataCollection', 'AllowTelemetry')
    good = not on and tel == 0
    out.append(('ok' if good else 'warn', 'Telemetri (Microsoft\'a veri gönderme)', 'Kapalı' if good else 'Açık', 'Kapalı',
                'Arka planda veri toplar ve gönderir; disk ve ağ kullanır.'))
    svc = [SERVICES[s] for s in SERVICES if not _svc_disabled(s)]
    out.append(('ok' if not svc else 'warn', 'Gereksiz Windows hizmetleri', ', '.join(svc) or 'kapalı', 'Kapalı',
                'Oyun PC\'sinde işe yaramayan hizmetler. Kapatmak güvenli, geri alınabilir.'))
    ad = reg(HKCU, r'Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo', 'Enabled')
    sug = reg(HKCU, r'Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager', 'SilentInstalledAppsEnabled')
    good = ad == 0 and sug == 0
    out.append(('ok' if good else 'info', 'Reklam ve uygulama önerileri', 'Kapalı' if good else 'Açık', 'Kapalı',
                'Başlat menüsü önerileri ve kendiliğinden kurulan uygulamalar.'))
    bga = reg(HKLM, r'SOFTWARE\Policies\Microsoft\Windows\AppPrivacy', 'LetAppsRunInBackground')
    out.append(('ok' if bga == 2 else 'warn', 'Mağaza uygulamaları arka planda', 'Engelli' if bga == 2 else 'Çalışabiliyor', 'Engelli',
                'Arka planda çalışan Mağaza uygulamaları işlemci ve RAM kullanır.'))
    do = reg(HKLM, r'SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization', 'DODownloadMode')
    out.append(('ok' if do == 0 else 'warn', 'Güncellemeleri başkalarına yükleme', 'Kapalı' if do == 0 else 'Açık', 'Kapalı',
                'Açıkken Windows güncellemeleri internetteki başka PC\'lere yükler; oyunda ping dalgalanır.'))
    pr = reg(HKLM, IFEO, 'CpuPriorityClass')
    out.append(('ok' if pr == 3 else 'warn', 'PUBG işlemci önceliği', 'Yüksek' if pr == 3 else 'Normal', 'Yüksek',
                'PUBG açıldığında Windows onu öne alır, arka plandaki programlar onu yavaşlatamaz. Oyun dosyasına dokunmaz.'))
    hib = reg(HKLM, r'SYSTEM\CurrentControlSet\Control\Power', 'HibernateEnabled') == 0 or not os.path.exists(r'C:\hiberfil.sys')
    out.append(('ok' if hib else 'info', 'Hazırda bekletme', 'Kapalı' if hib else 'Açık', 'Kapalı',
                'Kapatınca C:\'de RAM kadar (GB\'larca) yer açılır. Hızlı başlatma da kapanır.'))
    usb = _power_ac(*USB)
    if usb is not None:
        out.append(('ok' if usb == 0 else 'warn', 'USB seçmeli askıya alma', 'Kapalı' if usb == 0 else 'Açık', 'Kapalı',
                    'Açıkken Windows fare/kulaklığı uyutabilir: anlık kopma ve gecikme.'))
    pcie = _power_ac(*PCIE)
    if pcie is not None:
        out.append(('ok' if pcie == 0 else 'warn', 'PCIe güç tasarrufu (ekran kartı)', 'Kapalı' if pcie == 0 else 'Açık', 'Kapalı',
                    'Ekran kartı bağlantısının uyuyup uyanması anlık takılma yapabilir.'))
    x = _extra()
    eee = x.get('eee') or []
    if isinstance(eee, str):
        eee = [eee]
    out.append(('ok' if not eee else 'warn', 'Ağ kartı enerji tasarrufu', ', '.join(eee) or 'kapalı', 'Kapalı',
                'Energy Efficient / Green Ethernet açıkken ping dalgalanabilir.'))
    apps = x.get('apps') or []
    if isinstance(apps, str):
        apps = [apps]
    out.append(('ok' if not apps else 'info', 'Gereksiz hazır uygulamalar', ', '.join(APPS.get(a, a) for a in apps) or 'kaldırılmış',
                'Kaldırılmış', 'Yer kaplar, bazıları arka planda güncellenir.'))
    gpus = x.get('gpu') or []
    if isinstance(gpus, dict):
        gpus = [gpus]
    virt = [g['n'] for g in gpus if re.search(r'virtual|mumu|parsec|idd|spacedesk|basic display', g.get('n', ''), re.I)]
    if virt:
        out.append(('warn', 'Sanal ekran kartı', ', '.join(virt), 'Kaldır / devre dışı',
                    'Emülatör ya da uzaktan erişim programlarının sanal ekran kartı oyunla çakışıp çökmeye yol açabilir. '
                    'Kullanmıyorsan programı kaldır ya da Aygıt Yöneticisi → Görüntü bağdaştırıcıları\'ndan devre dışı bırak.'))
    crash = _amd_crashes()
    for g in gpus:
        if re.search(r'amd|radeon|nvidia|geforce|intel.*arc', g.get('n', ''), re.I):
            out.append(('warn' if crash else 'info', f"Ekran kartı sürücüsü ({g['n']})", f"{g.get('v')} · {g.get('d')}",
                        'Güncel, temiz kurulum' if crash else 'Güncel',
                        (f'Son 30 günde PUBG {crash} kez ekran kartı sürücüsünde çöktü. Sürücüyü güncelle; yeni sürüm yoksa '
                         'AMD Adrenalin / NVIDIA uygulamasından temiz kurulum (Factory Reset) yap.') if crash else
                        'Çökme ya da takılma olursa ilk iş sürücüyü güncelle.'))
    return out


def _script(vbs):
    svcs = ','.join(f"'{s}'" for s in (*TELEMETRY, *SERVICES))
    apps = ','.join(f"'{a}'" for a in APPS)
    vbs_part = r"""
Set-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\HypervisorEnforcedCodeIntegrity' Enabled 0 -Type DWord
Set-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard' EnableVirtualizationBasedSecurity 0 -Type DWord
$m+='Bellek bütünlüğü / VBS → Kapalı (yeniden başlatınca)'""" if vbs else ''
    return rf"""$ErrorActionPreference='SilentlyContinue'
$m=@()
function K($p){{ if(-not (Test-Path $p)){{ New-Item $p -Force | Out-Null }} }}
Enable-ComputerRestore -Drive 'C:\'
Checkpoint-Computer -Description 'PUBG_Izleyici_Oncesi' -RestorePointType MODIFY_SETTINGS -WarningVariable uyari
if($? -and -not $uyari){{ $m+="Geri yükleme noktası: PUBG_Izleyici_Oncesi" }} else {{ $m+="Geri yükleme noktası oluşturulamadı (Windows günde bir taneye izin verir)" }}
foreach($h in {svcs}){{ $s=Get-Service $h; if($s -and $s.StartType -ne 'Disabled'){{ Stop-Service $h -Force; Set-Service $h -StartupType Disabled; $m+="Hizmet kapatıldı: $h" }} }}
K 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\DataCollection'; Set-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\DataCollection' AllowTelemetry 0 -Type DWord
K 'HKCU:\Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo'; Set-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo' Enabled 0 -Type DWord
$c='HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; K $c
foreach($k in 'SubscribedContent-338388Enabled','SubscribedContent-338389Enabled','SubscribedContent-353694Enabled','SubscribedContent-353696Enabled','SystemPaneSuggestionsEnabled','SilentInstalledAppsEnabled','SoftLandingEnabled'){{ Set-ItemProperty $c $k 0 -Type DWord }}
$m+='Telemetri, reklam kimliği ve öneriler → Kapalı'
K 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\AppPrivacy'; Set-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\AppPrivacy' LetAppsRunInBackground 2 -Type DWord
K 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization'; Set-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\DeliveryOptimization' DODownloadMode 0 -Type DWord
$m+='Mağaza uygulamaları arka planda → Engelli; güncelleme paylaşımı → Kapalı'
$i='HKLM:\{IFEO}'; K $i; Set-ItemProperty $i CpuPriorityClass 3 -Type DWord; Set-ItemProperty $i IoPriority 3 -Type DWord
$m+='PUBG işlemci önceliği → Yüksek'
powercfg /setacvalueindex SCHEME_CURRENT {USB[0]} {USB[1]} 0
powercfg /setacvalueindex SCHEME_CURRENT {PCIE[0]} {PCIE[1]} 0
powercfg /setactive SCHEME_CURRENT
powercfg -h off
$m+='USB askıya alma ve PCIe güç tasarrufu → Kapalı; hazırda bekletme → Kapalı'
Get-NetAdapter -Physical | % {{ Disable-NetAdapterPowerManagement -Name $_.Name -NoRestart; Set-NetAdapterAdvancedProperty -Name $_.Name -RegistryKeyword '*EEE' -RegistryValue 0 -NoRestart; Set-NetAdapterAdvancedProperty -Name $_.Name -RegistryKeyword 'EnableGreenEthernet' -RegistryValue 0 -NoRestart }}
$m+='Ağ kartı enerji tasarrufu → Kapalı'
foreach($u in {apps}){{ $p=Get-AppxPackage -Name $u -AllUsers; if($p){{ $p | Remove-AppxPackage -AllUsers; $m+="Kaldırıldı: $u" }} }}{vbs_part}
$m | ConvertTo-Json | Out-File -FilePath '{psq(RESULT)}' -Encoding utf8
"""


def apply_windows(vbs=False):
    """Yönetici izni (UAC) ister, ayarları uygular; yapılanların listesini döndürür."""
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, 'windows_optimizasyon.ps1')
    with open(path, 'w', encoding='utf-8-sig') as f:
        f.write(_script(vbs))
    try:
        os.remove(RESULT)
    except OSError:
        pass
    r = subprocess.run(['powershell.exe', '-NoProfile', '-Command',
                        f"try {{ Start-Process powershell.exe -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "
                        f"'-NoProfile','-ExecutionPolicy','Bypass','-File','\"{psq(path)}\"' -ErrorAction Stop; 'ok' }} catch {{ 'iptal' }}"],
                       capture_output=True, text=True, encoding='utf-8', errors='ignore', timeout=900, creationflags=NOWIN)
    if 'iptal' in (r.stdout or ''):
        return ['Yönetici izni verilmedi, hiçbir şey değiştirilmedi.']
    try:
        with open(RESULT, encoding='utf-8-sig') as f:
            msgs = json.load(f)
        msgs = [msgs] if isinstance(msgs, str) else list(msgs)
    except (OSError, ValueError):
        return ['Ayarlar uygulanamadı (sonuç dosyası yok).']
    msgs.append('Bazı değişiklikler yeniden başlatınca etkinleşir. Geri almak için: Başlat → "Geri yükleme noktası oluştur" → '
                'Sistem Geri Yükleme → PUBG_Izleyici_Oncesi.')
    return msgs
