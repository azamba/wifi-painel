import json
import threading
import unittest
import urllib.error
import urllib.request

from painel import demo, dicas, rede, servidor, wifi
from painel.banco import Banco

SCAN = """BSS 02:aa:bb:cc:dd:01(on wlan0) -- associated
\tfreq: 5200.0
\tcapability: ESS Privacy (0x1511)
\tsignal: -40.00 dBm
\tlast seen: 100 ms ago
\tSSID: Caf\\xc3\\xa9
\tRSN:\t * Version: 1
\t\t * Authentication suites: PSK
\tHT operation:
\t\t * primary channel: 40
\t\t * secondary channel offset: below
\tVHT operation:
\t\t * channel width: 1 (80 MHz)
\t\t * center freq segment 1: 42
\t\t * center freq segment 2: 50
BSS 06:aa:bb:cc:dd:01(on wlan0)
\tfreq: 5200.0
\tsignal: -38.00 dBm
\tlast seen: 100 ms ago
\tSSID: Convidados
BSS 02:aa:bb:cc:dd:02(on wlan0)
\tfreq: 2452.0
\tcapability: ESS Privacy (0x1511)
\tsignal: -62.00 dBm
\tlast seen: 100 ms ago
\tSSID: Modem
\tBSS Load:
\t\t * station count: 1
\t\t * channel utilisation: 70/255
\tWPA:\t * Version: 1
\tHT operation:
\t\t * secondary channel offset: above
\tVHT operation:
\t\t * channel width: 0 (20 or 40 MHz)
\t\t * center freq segment 1: 0
BSS 02:aa:bb:cc:dd:03(on wlan0)
\tfreq: 2412.0
\tsignal: -50.00 dBm
\tlast seen: 99000 ms ago
\tSSID: Antiga
"""


class Wifi(unittest.TestCase):
    def test_scan(self):
        r = {x["bssid"][-2:]: x for x in wifi.ler_scan(SCAN) if x["ssid"] != "Convidados"}
        self.assertEqual(set(r), {"01", "02"})  # a rede vista há 99 s fica de fora
        self.assertEqual((r["01"]["ssid"], r["01"]["ini"], r["01"]["fim"], r["01"]["seguranca"]), ("Café", 5170, 5330, "WPA2"))
        self.assertTrue(r["01"]["conectada"])
        self.assertEqual((r["02"]["canal"], r["02"]["ini"], r["02"]["fim"], r["02"]["seguranca"]), (9, 2442, 2482, "WPA"))
        self.assertEqual((r["02"]["clientes"], r["02"]["uso"]), (1, 27))

    def test_agrupa_redes_do_mesmo_radio(self):
        g = wifi.agrupar(wifi.ler_scan(SCAN))
        self.assertEqual(len(g), 2)
        self.assertEqual(g[0]["ssids"], ["Café", "Convidados"])
        self.assertTrue(g[0]["conectada"])

    def test_faixas(self):
        self.assertEqual(wifi.faixa(2412), (2402, 2422))
        self.assertEqual(wifi.faixa(5180, "above", 1, 42, 0), (5170, 5250))
        self.assertEqual(wifi.faixa(5180, "above", 2, 50, 0), (5170, 5330))
        self.assertEqual(wifi.faixa(5180, "above", 0, 0, 0), (5170, 5210))
        self.assertEqual(wifi.faixa(5975, largura=80), (5945, 6025))
        self.assertEqual((wifi.canal(5955), wifi.canal(5745), wifi.canal(2484)), (1, 149, 14))

    def test_link(self):
        l = wifi.ler_link("Connected to 02:aa:bb:cc:dd:01 (on wlan0)\n\tSSID: X\n\tfreq: 5200.0\n\tsignal: -36 dBm\n\trx bitrate: 2401.9 MBit/s")
        self.assertEqual((l["sinal"], l["rx"], l["banda"]), (-36, 2402, "5"))
        self.assertIsNone(wifi.ler_link("Not connected."))


class Rede(unittest.TestCase):
    def test_ping(self):
        self.assertEqual(rede.ler_ping("5 packets, 0% packet loss\nrtt min/avg/max/mdev = 1.0/2.5/3.0/0.1 ms"), (2.5, 0))
        self.assertEqual(rede.ler_ping("5 packets, 100% packet loss"), (None, 100))

    def test_alvos_tem_limite(self):
        t = {"ip": "10.1.2.3", "prefixo": 8, "modem": None}
        self.assertEqual(len(rede.alvos(t)), 1022)
        self.assertEqual(rede.alvos({**t, "ip": "8.8.8.8"}), [])
        self.assertEqual(len(rede.alvos({"ip": "192.168.0.5", "prefixo": 24, "modem": "192.168.1.1"})), 508)

    def test_mdns_e_vizinhos(self):
        m = rede.ler_mdns('=;w;IPv4;x;Amazon Fire TV;local;192-168-0-5.local;192.168.0.5;1;"n=TV da sala"')
        self.assertEqual(m["192.168.0.5"]["nome"], "TV da sala")
        self.assertEqual(rede.ler_vizinhos("192.168.0.5 lladdr 02:00:00:00:00:05 REACHABLE\n192.168.0.6 FAILED"), {"192.168.0.5": "02:00:00:00:00:05"})


class Dicas(unittest.TestCase):
    link = {"bssid": "", "ssid": "Casa Exemplo", "banda": "5", "sinal": -38}
    modem = {"02:00:00:00:03:01", "02:00:00:00:03:02"}

    def titulos(self, *a, **k):
        return [d["titulo"] for d in dicas.gerar(*a, **k)]

    def test_modem_sobreposto(self):
        d = dicas.gerar(demo.redes(False), self.link, self.modem)
        agir = [x["texto"] for x in d if x["nivel"] == "agir"]
        self.assertEqual(len(agir), 2)
        self.assertTrue(any("160 dos 160 MHz" in t for t in agir) and any("20 dos 40 MHz" in t for t in agir))

    def test_vizinho_fora_do_canal_principal(self):
        r = {**demo.redes(True)[2], "freq": 2457, "canal": 10, "ini": 2427, "fim": 2467}
        t = self.titulos([demo.redes(True)[0], r, demo.redes(True)[3]], self.link)
        self.assertIn("Vizinho divide parte da faixa de 2,4 GHz", t)
        self.assertIn("2,4 GHz com 40 MHz de largura", t)
        self.assertIn("Nada importante para ajustar", t)

    def test_dica_e_barras_concordam(self):
        o = dicas.ocupacao(demo.redes(False), self.link, self.modem)["2.4"]
        livre = min(o, key=lambda c: c["nivel"])["canal"]
        texto = next(d["texto"] for d in dicas.gerar(demo.redes(False), self.link, self.modem) if "Vizinho forte" in d["titulo"])
        self.assertIn(f"O canal {livre} é o menos disputado", texto)

    def test_melhor_canal(self):
        self.assertEqual(dicas.melhor_canal_24([r for r in demo.redes(True) if r["ssid"] == "Vizinho A"]), 11)
        atual = {"ini": 5170, "fim": 5330}
        self.assertEqual(dicas.melhor_bloco_5(demo.redes(True), atual), 149)  # vizinho fraco não impede
        forte = [{"ini": 5735, "fim": 5815, "banda": "5", "sinal": -50}]
        self.assertEqual(dicas.melhor_bloco_5(forte, atual), 100)

    def test_tudo_certo_e_instavel(self):
        so5 = [r for r in demo.redes(True) if r["banda"] == "5"]
        self.assertIn("Nada importante para ajustar", self.titulos(so5, self.link))
        ruim = [{"alvo": "roteador", "ms": 60, "perda": 10}] * 6
        self.assertIn("O trecho de Wi-Fi está instável", self.titulos(so5, self.link, amostras=ruim))
        op = [{"alvo": "roteador", "ms": 5, "perda": 0}] * 6 + [{"alvo": "internet", "ms": None, "perda": 100}] * 6
        self.assertIn("O Wi-Fi está bom, a internet não", self.titulos(so5, self.link, amostras=op))

    def test_caminho(self):
        def am(alvo, ms, perda=0):
            return [{"alvo": alvo, "ms": ms, "perda": perda}] * 6
        topo = {"gateway": "192.168.0.1", "modem": "192.168.1.1"}

        def estados(*a):
            c = dicas.caminho(sum(a, []), topo)
            return [n["estado"] for n in c["nos"]], c["resumo"]
        self.assertEqual(estados(am("roteador", 5), am("modem", 6), am("internet", 20))[0], ["bom"] * 3)
        e, r = estados(am("roteador", 5), am("modem", None, 100), am("internet", 20))
        self.assertEqual((e[1], r), ("mudo", "Tudo fluindo bem até a internet."))  # modem que ignora ping não é defeito
        self.assertIn("operadora", estados(am("roteador", 5), am("modem", 6), am("internet", 200))[1])
        self.assertIn("Wi-Fi", estados(am("roteador", 90), am("modem", 95), am("internet", 120))[1])
        self.assertEqual(estados()[0], ["medindo"] * 3)
        self.assertEqual(len(dicas.caminho([])["nos"]), 2)

    def test_ocupacao(self):
        o = dicas.ocupacao(demo.redes(False), self.link, self.modem)
        n = {c["canal"]: c for c in o["5"]}
        self.assertEqual([c for c in n if n[c]["seu"]], [36, 52])
        self.assertEqual((n[36]["rotulo"], n[100]["rotulo"], n[100]["nivel"]), ("disputado", "livre", 0))
        self.assertEqual([c["canal"] for c in o["2.4"] if c["seu"]], [6])

    def test_sem_wifi(self):
        self.assertEqual(len(dicas.gerar([], None)), 1)


class Servidor(unittest.TestCase):
    def setUp(self):
        self.b = Banco(":memory:")
        demo.preencher(self.b)
        self.h = servidor.criar(servidor.Painel(self.b, demo=True), 0)
        self.p = self.h.server_address[1]
        threading.Thread(target=self.h.serve_forever, daemon=True).start()

    def tearDown(self):
        self.h.shutdown()
        self.h.server_close()
        self.b.c.close()

    def pedir(self, caminho, corpo=None, **cab):
        dados = None if corpo is None else json.dumps(corpo).encode()
        cab = {"Content-Type": "application/json", **{k.replace("_", "-"): v for k, v in cab.items()}}
        try:
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{self.p}{caminho}", dados, cab)) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read()

    def test_estado_e_edicao(self):
        e = json.loads(self.pedir("/api/estado")[1])
        self.assertEqual(sum(a["estado"] == "novo" for a in e["aparelhos"]), 1)
        self.assertEqual(self.pedir("/api/aparelho", {"chave": "02:00:00:00:10:2f", "nome": "Tablet", "conhecido": True})[0], 200)
        e = json.loads(self.pedir("/api/estado")[1])
        self.assertIn(("Tablet", "conhecido"), [(a["apelido"], a["estado"]) for a in e["aparelhos"]])
        self.assertEqual(self.pedir("/api/rede", {"bssid": "02:00:00:00:03:01", "minha": False})[0], 200)
        self.assertNotIn("02:00:00:00:03:01", self.b.minhas())
        self.assertTrue(json.loads(self.pedir("/api/historico?horas=24")[1])["latencia"])
        semana = json.loads(self.pedir("/api/semana")[1])
        self.assertEqual(len({d["dia"] for d in semana}), 7)
        self.assertGreater(max(d["ms"] for d in semana), 60)

    def test_pegadinha_desligada_por_padrao(self):
        self.assertFalse(json.loads(self.pedir("/api/estado")[1])["pegadinha"])

    def test_barra_outros_sites(self):
        self.assertEqual(self.pedir("/api/estado", Host="malicioso.example")[0], 403)
        self.assertEqual(self.pedir("/api/varrer", {}, Origin="http://malicioso.example")[0], 403)
        self.assertEqual(self.pedir("/api/varrer", {}, Content_Type="text/plain")[0], 403)
        self.assertEqual(self.pedir("/../wifi_painel.py")[0], 404)
        self.assertEqual(self.pedir("/api/rede", {"bssid": "x", "minha": True})[0], 400)


if __name__ == "__main__":
    unittest.main()
