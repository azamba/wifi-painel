"""Descoberta de aparelhos e medição de latência na rede local."""
import ipaddress
import json
import re
import socket
from concurrent.futures import ThreadPoolExecutor

from .wifi import rodar

PORTAS = (22, 53, 80, 443, 445, 554, 631, 8009, 9100, 62078)
CASA = ipaddress.ip_network("192.168.0.0/16")
_fabricantes = None


def fabricante(mac):
    """Nome do fabricante pelo começo do MAC (arquivo do pacote hwdata)."""
    global _fabricantes
    if not mac:
        return ""
    if int(mac[:2], 16) & 2:
        return "MAC aleatório"
    if _fabricantes is None:
        _fabricantes = {}
        for arq in ("/usr/share/hwdata/oui.txt", "/var/lib/ieee-data/oui.txt", "/usr/share/ieee-data/oui.txt"):
            try:
                with open(arq, encoding="utf-8", errors="ignore") as f:
                    for linha in f:
                        m = re.match(r"([0-9A-F]{6})\s+\(base 16\)\s+(.+)", linha)
                        if m:
                            _fabricantes[m[1]] = m[2].strip()
                break
            except OSError:
                continue
    return _fabricantes.get(mac.replace(":", "").upper()[:6], "")


def topologia(iface):
    """Endereço local, gateway e, se houver, um segundo roteador acima dele."""
    try:
        dados = json.loads(rodar(["ip", "-j", "-4", "addr", "show", "dev", iface]) or "[]")
        info = next(a for d in dados for a in d.get("addr_info", []) if a.get("scope") == "global")
        rotas = json.loads(rodar(["ip", "-j", "-4", "route", "show", "default", "dev", iface]) or "[]")
    except (ValueError, StopIteration):
        return None
    gw = next((r["gateway"] for r in rotas if r.get("gateway")), None)
    try:
        with open(f"/sys/class/net/{iface}/address") as f:
            mac = f.read().strip()
    except OSError:
        mac = ""
    return {"ip": info["local"], "prefixo": info["prefixlen"], "mac": mac, "gateway": gw, "modem": None}


def achar_modem(gateway, destino):
    """Segundo salto só conta como modem da casa se for 192.168.x.x.

    Outras faixas privadas nesse ponto costumam ser a rede da operadora,
    que não deve ser varrida.
    """
    for m in re.finditer(r"(?m)^\s*2:\s+(\d+\.\d+\.\d+\.\d+)", rodar(["tracepath", "-n", "-m", "2", destino], 8)):
        if m[1] != gateway and ipaddress.ip_address(m[1]) in CASA:
            return m[1]
    return None


def alvos(topo):
    """Endereços a varrer: a rede local (no máximo /22) e o /24 do modem."""
    ip = ipaddress.ip_address(topo["ip"])
    if not ip.is_private:
        return []
    redes = [ipaddress.ip_network(f"{ip}/{max(topo['prefixo'], 22)}", strict=False)]
    if topo["modem"]:
        extra = ipaddress.ip_network(topo["modem"] + "/24", strict=False)
        if not extra.overlaps(redes[0]):
            redes.append(extra)
    return [str(h) for r in redes for h in r.hosts()]


def _responde(ip):
    for _ in range(2):  # celulares em economia de energia perdem o primeiro ping
        if " ttl=" in rodar(["ping", "-n", "-c1", "-W1", ip], 4):
            return ip
    return None


def ler_vizinhos(texto):
    return {m[1]: m[2] for m in re.finditer(
        r"(?m)^(\d+\.\d+\.\d+\.\d+) .*?lladdr ([0-9a-f:]{17}) (?!FAILED)", texto)}


def ler_mdns(texto):
    """Lê `avahi-browse -atrp`: devolve {ip: {nome, servicos}}."""
    achados = {}
    for linha in texto.splitlines():
        c = linha.split(";")
        if len(c) < 9 or c[0] != "=" or not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", c[7]):
            continue
        d = achados.setdefault(c[7], {"nome": "", "servicos": []})
        if c[4] not in d["servicos"]:
            d["servicos"].append(c[4])
        amigavel = re.search(r'"(?:fn|n)=([^"]{2,60})"', linha) if "googlecast" in c[4] or "Amazon" in c[4] else None
        if amigavel:
            d["nome"] = amigavel[1]
        elif not d["nome"] and not re.match(r"[\d-]+\.local", c[6]):
            d["nome"] = c[6].removesuffix(".local")
    return achados


def _detalhes(ip):
    abertas = []
    for p in PORTAS:
        with socket.socket() as s:
            s.settimeout(0.4)
            if s.connect_ex((ip, p)) == 0:
                abertas.append(p)
    partes = rodar(["avahi-resolve", "-a", ip], 6).split()
    return ip, abertas, partes[-1].removesuffix(".local") if len(partes) > 1 else ""


def adivinhar_tipo(a, topo):
    texto = " ".join([a["nome"], a["fabricante"], *a["servicos"]]).lower()
    if a["ip"] == topo["ip"]:
        return "Este computador"
    if a["ip"] == topo["gateway"]:
        return "Roteador principal"
    if a["ip"] == topo["modem"]:
        return "Modem da operadora"
    for chaves, tipo in ((("fire tv", "firetv", "googlecast", "roku", "appletv"), "TV ou streaming"),
                         (("ipp", "printer", "pdl-datastream"), "Impressora"),
                         (("android",), "Celular ou tablet Android"),
                         (("iphone", "ipad"), "iPhone ou iPad")):
        if any(c in texto for c in chaves):
            return tipo
    if 62078 in a["portas"]:
        return "Provável iPhone ou iPad"
    if 9100 in a["portas"] or 631 in a["portas"]:
        return "Provável impressora"
    if 554 in a["portas"]:
        return "Provável câmera"
    if 80 in a["portas"] or 443 in a["portas"]:
        return "Equipamento com página web"
    return "Não identificado"


def descobrir(iface, topo):
    with ThreadPoolExecutor(2) as fora, ThreadPoolExecutor(100) as e:
        mdns = fora.submit(rodar, ["avahi-browse", "-atrp"], 12)
        vivos = {ip for ip in e.map(_responde, alvos(topo)) if ip}
        nomes = ler_mdns(mdns.result())
        macs = ler_vizinhos(rodar(["ip", "neigh", "show", "nud", "reachable", "dev", iface]))
        macs_todos = ler_vizinhos(rodar(["ip", "neigh", "show", "dev", iface]))
        # quem respondeu no nível da rede, mas ignora ping, também conta
        vivos |= set(macs) | {topo["ip"]}
        detalhes = list(e.map(_detalhes, vivos))
    saida = []
    for ip, portas, nome in detalhes:
        mac = topo["mac"] if ip == topo["ip"] else macs_todos.get(ip, "")
        m = nomes.get(ip, {"nome": "", "servicos": []})
        a = {"chave": mac or ip, "ip": ip, "mac": mac, "fabricante": fabricante(mac),
             "nome": m["nome"] or nome, "servicos": m["servicos"], "portas": portas}
        a["tipo"] = adivinhar_tipo(a, topo)
        saida.append(a)
    return sorted(saida, key=lambda a: ipaddress.ip_address(a["ip"]))


def ler_ping(texto):
    """Devolve (média em ms ou None, perda em %)."""
    perda = re.search(r"([\d.]+)% packet loss", texto)
    media = re.search(r"= [\d.]+/([\d.]+)/", texto)
    return (float(media[1]) if media else None), (float(perda[1]) if perda else 100.0)


def latencia(ip, n=5):
    return ler_ping(rodar(["ping", "-n", "-c", str(n), "-i", "0.2", "-W1", ip], n + 4))
