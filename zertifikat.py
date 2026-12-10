"""
zertifikat.py - Legt ein selbst erstelltes Code-Signatur-Zertifikat "CN=NemiCLI" an.

Aufruf:   python zertifikat.py

Einmalig. Das Zertifikat (mit privatem Schlüssel) liegt danach im
Zertifikatsspeicher des angemeldeten Nutzers; build_exe.py signiert damit.
Damit Windows die Signatur auf DIESEM Rechner als vertrauenswürdig anzeigt,
kommt der öffentliche Teil zusätzlich in "Vertrauenswürdige Stammzertifizierungs-
stellen" und "Vertrauenswürdige Herausgeber" des Nutzers – Windows fragt dabei
einmal nach. Auf anderen Rechnern gilt es nicht; dafür braucht es ein
Zertifikat einer anerkannten Stelle.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ZERTIFIKAT = "CN=NemiCLI"
JAHRE = 5


def _powershell() -> str:
    """Voller Pfad: ein bloßer Name würde zuerst im aktuellen Ordner gesucht."""
    import os
    exe = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(exe) if exe.is_file() else "powershell"


def _ps(skript: str) -> subprocess.CompletedProcess:
    # Windows PowerShell gibt umgeleitet in der OEM-Codepage aus; UTF-8 ohne BOM erzwingen.
    skript = "[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false\n" + skript
    return subprocess.run([_powershell(), "-NoProfile", "-Command", skript],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def vorhanden() -> str:
    r = _ps(r"Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | "
            f"Where-Object {{ $_.Subject -eq '{ZERTIFIKAT}' -and $_.NotAfter -gt (Get-Date) }} | "
            "ForEach-Object { \"$($_.Thumbprint)  gültig bis $($_.NotAfter.ToString('dd.MM.yyyy'))\" }")
    return (r.stdout or "").strip()


def anlegen() -> int:
    cer = Path(tempfile.gettempdir()) / "NemiCLI-Signatur.cer"
    skript = "\n".join([
        "$ErrorActionPreference='Stop'",
        f"$z = New-SelfSignedCertificate -Type CodeSigningCert -Subject '{ZERTIFIKAT}' "
        r"-CertStoreLocation Cert:\CurrentUser\My -KeyAlgorithm RSA -KeyLength 3072 "
        # Der Schlüssel verlässt den Speicher nie; ca=false: das vertraute Zertifikat beglaubigt keine anderen.
        "-KeyExportPolicy NonExportable -TextExtension @('2.5.29.19={text}ca=false') "
        f"-HashAlgorithm SHA256 -NotAfter (Get-Date).AddYears({JAHRE})",
        "try {",
        f"  Export-Certificate -Cert $z -FilePath '{cer}' | Out-Null",
        r"  Import-Certificate -FilePath '" + str(cer) + r"' -CertStoreLocation Cert:\CurrentUser\TrustedPublisher | Out-Null",
        r"  Import-Certificate -FilePath '" + str(cer) + r"' -CertStoreLocation Cert:\CurrentUser\Root | Out-Null",
        # Vertrauen abgelehnt: Zertifikat und Herausgeber-Eintrag wieder weg, sonst meldet der nächste Aufruf „schon da“
        r"} catch { Remove-Item ('Cert:\CurrentUser\My\' + $z.Thumbprint) -ErrorAction SilentlyContinue; "
        r"Remove-Item ('Cert:\CurrentUser\TrustedPublisher\' + $z.Thumbprint) -ErrorAction SilentlyContinue; throw }",
        f"finally {{ Remove-Item '{cer}' -ErrorAction SilentlyContinue }}",
        '"$($z.Thumbprint)"',
    ])
    r = _ps(skript)
    if r.returncode != 0:
        print("Fehlgeschlagen:\n" + (r.stderr or r.stdout).strip())
        return 1
    print(f"Zertifikat angelegt: {ZERTIFIKAT}  (Fingerabdruck {r.stdout.strip()})")
    print("Jetzt 'python build_exe.py' – die exe-Dateien werden damit signiert.")
    return 0


def main() -> int:
    if not sys.platform.startswith("win"):
        print("Nur unter Windows.")
        return 1
    schon = vorhanden()
    if schon:
        print(f"Zertifikat {ZERTIFIKAT} ist schon da: {schon}")
        return 0
    print(f"Lege ein Code-Signatur-Zertifikat {ZERTIFIKAT} an ({JAHRE} Jahre gültig).")
    print("Windows fragt gleich, ob dem Zertifikat vertraut werden soll – mit 'Ja' bestätigen.")
    return anlegen()


if __name__ == "__main__":
    raise SystemExit(main())
