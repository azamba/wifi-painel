"""Servidor local: junta coleta, histórico e a página."""
import json
import mimetypes
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import dicas, rede, wifi

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
ARQUIVOS = {"/": "index.html", "/app.js": "app.js", "/mapa.js": "mapa.js", "/estilo.css": "estilo.css"}


class Painel:
    def __init__(self, banco, destino="1.1.1.1", intervalo=30, demo=False, pegadinha=False):
        self.pegadinha = pegadinha
        self.banco, self.destino, self.intervalo, self.demo = banco, destino, intervalo, demo
        self.fase, self.erro, self.topo = None, None, None
        self.trava, self.radio = threading.Lock(), threading.Lock()

    def varrer(self):
        """Começa uma varredura em segundo plano; False se já houver uma."""
        with self.trava:
            if self.fase:
                return False
            self.fase, self.erro = "Preparando", None
        threading.Thread(target=self._varrer, daemon=True).start()
        return True

    def _varrer(self):
        try:
            if self.demo:
                self.fase = "Simulando varredura"
                time.sleep(1.5)
                return
            # o escaneamento tira o rádio do canal e estragaria os pings
            with self.radio:
                inicio = time.time()
                iface = wifi.interface_wifi()
                if not iface:
                    raise RuntimeError("Nenhuma interface Wi-Fi encontrada. Confira se o comando iw está instalado.")
                self.fase = "Escaneando redes Wi-Fi"
                redes = wifi.escanear(iface)
                topo = rede.topologia(iface)
                if topo:
                    self.fase = "Procurando aparelhos"
                    topo["modem"] = rede.achar_modem(topo["gateway"], self.destino) if self.destino else None
                    self.topo = topo
                    self.banco.registrar_aparelhos(rede.descobrir(iface, topo))
                self.banco.salvar_varredura({"redes": redes, "link": wifi.link(iface), "topo": topo, "inicio": inicio})
                self.banco.limpar()
        except Exception as e:  # a página mostra o erro em vez de ficar esperando
            self.erro = str(e)
            print("Erro na varredura:", repr(e), file=sys.stderr)
        finally:
            self.fase = None

    def medir(self):
        with self.radio:
            iface = wifi.interface_wifi()
            topo = rede.topologia(iface) if iface else None
            if not topo or not topo["gateway"]:
                return
            if self.topo and self.topo["gateway"] == topo["gateway"]:
                topo["modem"] = self.topo["modem"]
            alvos = [("roteador", topo["gateway"]), ("modem", topo["modem"]), ("internet", self.destino)]
            medidas = [(n, *rede.latencia(ip)) for n, ip in alvos if ip]
            lk = wifi.link(iface)
            self.banco.amostrar(medidas, lk and lk["sinal"])

    def medir_sempre(self):
        while True:
            try:
                self.medir()
            except Exception as e:
                print("Erro na medição:", repr(e), file=sys.stderr)
            time.sleep(self.intervalo)

    def estado(self, id=None):
        v = self.banco.varredura(id)
        base = {"fase": self.fase, "erro": self.erro, "demo": self.demo, "pegadinha": self.pegadinha, "varreduras": self.banco.varreduras(), "atual": None}
        if not v:
            return base
        minhas = self.banco.minhas()
        uso, outros, _ = dicas.separar(v["redes"], v["link"], minhas)
        papel = {**{r["bssid"]: "uso" for r in uso}, **{r["bssid"]: "minha" for r in outros}}
        for r in v["redes"]:
            r["papel"] = papel.get(r["bssid"], "vizinho")
        v["ocupacao"] = dicas.ocupacao(v["redes"], v["link"], minhas)
        base["atual"] = v
        if id is None:
            ap = self.banco.aparelhos(v["inicio"])
            base["aparelhos"] = ap
            recentes = self.banco.recentes()
            base["caminho"] = dicas.caminho(recentes, v["topo"])
            base["dicas"] = dicas.gerar(v["redes"], v["link"], minhas, v["topo"], recentes,
                                        sum(a["estado"] == "novo" and a["presente"] for a in ap))
        return base


def criar(painel, porta):
    class Pedido(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _permitido(self):
            """Barra outros sites que tentem falar com o painel pelo navegador."""
            p = self.server.server_address[1]
            locais = {f"127.0.0.1:{p}", f"localhost:{p}"}
            origem = self.headers.get("Origin")
            return self.headers.get("Host") in locais and (origem is None or origem.removeprefix("http://") in locais)

        def _enviar(self, status, corpo, tipo="application/json"):
            if not isinstance(corpo, bytes):
                corpo = json.dumps(corpo).encode()
            self.send_response(status)
            self.send_header("Content-Type", tipo + "; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(corpo)

        def do_GET(self):
            if not self._permitido():
                return self._enviar(403, {"erro": "origem não permitida"})
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path in ARQUIVOS:
                nome = ARQUIVOS[u.path]
                with open(os.path.join(WEB, nome), "rb") as f:
                    return self._enviar(200, f.read(), mimetypes.guess_type(nome)[0] or "text/plain")
            if u.path == "/api/estado":
                return self._enviar(200, painel.estado())
            m = re.fullmatch(r"/api/varredura/(\d{1,12})", u.path)
            if m:
                e = painel.estado(int(m[1]))["atual"]
                return self._enviar(200 if e else 404, e)
            if u.path == "/api/semana":
                return self._enviar(200, painel.banco.semana())
            if u.path == "/api/historico":
                h = q.get("horas", ["1"])[0]
                return self._enviar(200, painel.banco.serie(int(h) if h in ("1", "24", "168") else 1))
            self._enviar(404, {"erro": "não encontrado"})

        def do_POST(self):
            if not self._permitido() or self.headers.get("Content-Type") != "application/json":
                return self._enviar(403, {"erro": "origem não permitida"})
            try:
                n = int(self.headers.get("Content-Length", 0))
                if not 0 <= n <= 10000:
                    raise ValueError
                d = json.loads(self.rfile.read(n) or b"{}")
                if self.path == "/api/varrer":
                    return self._enviar(202, {"iniciou": painel.varrer()})
                if self.path == "/api/aparelho":
                    ok = painel.banco.editar_aparelho(str(d["chave"]), str(d["nome"]).strip()[:60], bool(d["conhecido"]))
                    return self._enviar(200 if ok else 404, {"ok": bool(ok)})
                if self.path == "/api/rede":
                    if not re.fullmatch(r"[0-9a-f:]{17}", str(d["bssid"])):
                        raise ValueError
                    painel.banco.marcar_minha(d["bssid"], bool(d["minha"]))
                    return self._enviar(200, {"ok": True})
            except (ValueError, KeyError, TypeError):
                return self._enviar(400, {"erro": "pedido inválido"})
            self._enviar(404, {"erro": "não encontrado"})

    return ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
