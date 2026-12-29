"""Dados fictícios para `--demo`: servem para testar a tela e fazer capturas."""
import math
import random
import time


def _r(bssid, ssid, freq, ini, fim, sinal, canal, **k):
    return {"bssid": bssid, "ssid": ssid, "ssids": [ssid], "freq": freq, "banda": "2.4" if freq < 3000 else "5",
            "canal": canal, "ini": ini, "fim": fim, "sinal": sinal, "seguranca": "WPA2", "modelo": "", "clientes": None,
            "uso": None, "conectada": False, **k}


def redes(depois):
    base = [
        _r("02:00:00:00:00:01", "Casa Exemplo", 5200, 5170, 5330, -38, 40, conectada=True, ssids=["Casa Exemplo", "Convidados"]),
        _r("02:00:00:00:00:02", "Casa Exemplo", 5200, 5170, 5330, -66, 40),
        _r("02:00:00:00:01:01", "Casa Exemplo", 2432, 2422, 2462, -41, 5, ssids=["Casa Exemplo", "Convidados"]),
        _r("02:00:00:00:02:01", "Vizinho A", 2417, 2407, 2447, -72, 2),
        _r("02:00:00:00:02:02", "Vizinho B", 2462, 2452, 2472, -81, 11),
        _r("02:00:00:00:02:03", "Vizinho C", 5745, 5735, 5815, -84, 149)]
    if not depois:
        base += [_r("02:00:00:00:03:01", "Modem-2.4G", 2452, 2442, 2482, -60, 9, clientes=1, uso=27),
                 _r("02:00:00:00:03:02", "Modem-5G", 5300, 5170, 5330, -69, 60, clientes=2, uso=5)]
    return base


def preencher(banco):
    agora = time.time()
    link = {"bssid": "02:00:00:00:00:01", "ssid": "Casa Exemplo", "freq": 5200, "banda": "5", "sinal": -38, "rx": 2402, "tx": 2402}
    topo = {"ip": "192.168.0.20", "prefixo": 24, "mac": "02:00:00:00:10:20", "gateway": "192.168.0.1", "modem": "192.168.1.1"}
    for b in ("02:00:00:00:03:01", "02:00:00:00:03:02"):
        banco.marcar_minha(b, True)
    for depois, quando in ((True, agora - 86400), (False, agora - 60)):
        banco.salvar_varredura({"redes": redes(depois), "link": link, "topo": topo, "inicio": quando - 30}, quando)

    def ap(n, nome, tipo, fab):
        mac = f"02:00:00:00:10:{n:02x}"
        return {"chave": mac, "ip": f"192.168.0.{n}", "mac": mac, "fabricante": fab, "nome": nome, "servicos": [], "portas": [], "tipo": tipo}
    lista = [ap(1, "", "Roteador principal", "Fabricante Exemplo"), ap(20, "notebook", "Este computador", "Fabricante Exemplo"),
             ap(31, "Android_EXEMPLO", "Celular ou tablet Android", "MAC aleatório"), ap(32, "TV da sala", "TV ou streaming", "Fabricante Exemplo")]
    banco.registrar_aparelhos(lista, agora - 86400)
    banco.registrar_aparelhos([*lista, ap(47, "", "Não identificado", "MAC aleatório")], agora - 60)
    banco.editar_aparelho("02:00:00:00:10:20", "Notebook da Ana", True)
    sorte = random.Random(7)
    # a cada 1 min no último dia e a cada 10 min no resto da semana
    for i in [*range(7 * 1440, 1440, -10), *range(1440, 0, -1)]:
        t, onda = agora - i * 60, math.sin(i / 90)
        hora = time.localtime(t).tm_hour
        noite = {19: 20, 20: 48, 21: 70, 22: 38}.get(hora, 0) if i > 90 else 0  # operadora cheia à noite
        pico = 30 if sorte.random() < .012 else 0
        banco.amostrar([("roteador", 5 + onda + sorte.random() * 2 + pico, 0), ("modem", 7 + onda + sorte.random() * 2 + pico, 0),
                        ("internet", 19 + 2 * onda + sorte.random() * 4 + pico + noite * (.6 + sorte.random() * .6), 0)],
                       -39 + 3 * onda + sorte.random() * 2, t)
