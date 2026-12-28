"""Leitura das redes Wi-Fi com `iw` e `nmcli`. Nada aqui precisa de root."""
import re
import subprocess
import time


def rodar(cmd, limite=10):
    """Executa um comando e devolve a saída; '' se faltar, falhar ou demorar."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                              timeout=limite, env=_ambiente()).stdout
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""


def _ambiente():
    import os
    return {**os.environ, "LC_ALL": "C"}


def interface_wifi():
    """Interface Wi-Fi conectada; se nenhuma estiver, a primeira do tipo managed."""
    achadas = []
    for bloco in re.split(r"(?m)^\s*Interface ", rodar(["iw", "dev"]))[1:]:
        if "type managed" in bloco:
            achadas.append((("ssid " in bloco), bloco.split()[0]))
    return max(achadas)[1] if achadas else None


def _ssid(texto):
    """O iw escreve bytes fora do ASCII como \\xNN."""
    bruto = re.sub(rb"\\x([0-9a-fA-F]{2})", lambda m: bytes([int(m[1], 16)]),
                   texto.encode("utf-8", "replace"))
    return bruto.decode("utf-8", "replace").strip("\0 ")


def banda(freq):
    return "2.4" if freq < 3000 else "5" if freq < 5945 else "6"


def canal(freq):
    if freq == 2484:
        return 14
    if freq < 3000:
        return round((freq - 2407) / 5)
    return round((freq - (5000 if freq < 5945 else 5950)) / 5)


def faixa(freq, desloc="", vht=None, seg1=0, seg2=0, largura=None):
    """Devolve (início, fim) em MHz do espaço que a rede ocupa."""
    if freq >= 5945:
        n = max(1, (largura or 20) // 20)
        bloco = (canal(freq) - 1) // 4 // n * n
        ini = 5945 + 20 * bloco
        return ini, ini + 20 * n
    if vht and seg1 and freq > 3000:
        if vht == 1 and abs(seg2 - seg1) == 8:
            centro, larg = seg2, 160
        elif vht == 2:
            centro, larg = seg1, 160
        else:
            centro, larg = seg1, 80
        meio = 5000 + 5 * centro
        if meio - larg / 2 <= freq <= meio + larg / 2:
            return meio - larg // 2, meio + larg // 2
    meio = freq + {"above": 10, "below": -10}.get(desloc, 0)
    larg = 40 if desloc in ("above", "below") else 20
    return meio - larg // 2, meio + larg // 2


def ler_scan(texto, larguras=None, idade_max=30000):
    """Converte a saída de `iw dev X scan dump` em uma lista de redes."""
    redes = []
    for bloco in re.split(r"(?m)^BSS (?=[0-9a-f]{2}:)", texto)[1:]:
        def pega(padrao, tipo=str, senao=None):
            m = re.search(padrao, bloco, re.M)
            return tipo(m[1]) if m else senao

        freq = round(pega(r"^\tfreq: ([\d.]+)", float, 0))
        sinal = pega(r"^\tsignal: (-?[\d.]+)", float)
        if not freq or sinal is None or pega(r"last seen: (\d+) ms ago", int, 0) > idade_max:
            continue
        bssid = bloco[:17]
        ini, fim = faixa(freq, pega(r"secondary channel offset: (above|below)", senao=""),
                         pega(r"^\t\t \* channel width: (\d)", int),
                         pega(r"center freq segment 1: (\d+)", int, 0),
                         pega(r"center freq segment 2: (\d+)", int, 0),
                         (larguras or {}).get(bssid))
        rsn = re.search(r"^\tRSN:.*(?:\n\t\t.*)*", bloco, re.M)
        if rsn:
            seg = "WPA3" if "SAE" in rsn[0] and "PSK" not in rsn[0] else "WPA2/WPA3" if "SAE" in rsn[0] else \
                "Aberta (OWE)" if "OWE" in rsn[0] else "WPA2"
            if re.search(r"^\tWPA:", bloco, re.M):
                seg = "WPA/WPA2"
        elif re.search(r"^\tWPA:", bloco, re.M):
            seg = "WPA"
        else:
            seg = "WEP" if re.search(r"^\tcapability:.*Privacy", bloco, re.M) else "Aberta"
        uso = pega(r"channel utilisation: (\d+)/255", int)
        redes.append({
            "bssid": bssid, "ssid": _ssid(pega(r"^\tSSID: (.*)$", senao="")),
            "freq": freq, "banda": banda(freq), "canal": canal(freq), "ini": ini, "fim": fim,
            "sinal": round(sinal), "seguranca": seg, "modelo": pega(r"\* Model: (.*)$", senao=""),
            "clientes": pega(r"station count: (\d+)", int),
            "uso": None if uso is None else round(uso / 255 * 100),
            "conectada": "-- associated" in bloco.split("\n")[0],
        })
    return redes


def agrupar(redes):
    """Une as redes virtuais (convidados, IoT) que saem do mesmo rádio físico.

    Elas usam o mesmo canal e um BSSID que só difere no primeiro byte.
    """
    grupos = {}
    for r in redes:
        grupos.setdefault((r["freq"], r["bssid"][3:]), []).append(r)
    saida = []
    for g in grupos.values():
        g.sort(key=lambda r: (not r["conectada"], int(r["bssid"][:2], 16) & 2, r["ssid"] == "", r["bssid"]))
        saida.append({**g[0], "sinal": max(r["sinal"] for r in g),
                      "modelo": next((r["modelo"] for r in g if r["modelo"]), ""),
                      "ssids": list(dict.fromkeys(r["ssid"] for r in g if r["ssid"]))})
    return sorted(saida, key=lambda r: -r["sinal"])


def _larguras_nmcli():
    saida = rodar(["nmcli", "-t", "-e", "no", "-f", "BANDWIDTH,BSSID", "dev", "wifi", "list", "--rescan", "no"])
    return {m[2].lower(): int(m[1]) for m in re.finditer(r"(?m)^(\d+) MHz:([0-9A-Fa-f:]{17})$", saida)}


def escanear(iface, passagens=5, pausa=6):
    """Várias passagens: uma só perde redes, e o sistema às vezes ignora o pedido."""
    vistas = {}
    for _ in range(passagens):
        rodar(["nmcli", "dev", "wifi", "rescan", "ifname", iface])
        time.sleep(pausa)
        for r in ler_scan(rodar(["iw", "dev", iface, "scan", "dump"]), _larguras_nmcli()):
            vistas[r["bssid"]] = r
    return agrupar(vistas.values())


def ler_link(texto):
    m = re.search(r"Connected to (\S+)", texto)
    if not m:
        return None

    def num(padrao):
        n = re.search(padrao, texto)
        return round(float(n[1])) if n else None
    ssid = re.search(r"(?m)^\s*SSID: (.*)$", texto)
    freq = num(r"freq: ([\d.]+)")
    return {"bssid": m[1], "ssid": _ssid(ssid[1]) if ssid else "", "freq": freq,
            "banda": banda(freq) if freq else None, "sinal": num(r"signal: (-?\d+)"),
            "rx": num(r"rx bitrate: ([\d.]+)"), "tx": num(r"tx bitrate: ([\d.]+)")}


def link(iface):
    return ler_link(rodar(["iw", "dev", iface, "link"]))
