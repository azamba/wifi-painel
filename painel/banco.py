"""Histórico em SQLite, guardado só neste computador."""
import json
import os
import sqlite3
import threading
import time

RETENCAO = 30 * 86400


class Banco:
    def __init__(self, caminho):
        if caminho != ":memory:":
            os.makedirs(os.path.dirname(caminho), mode=0o700, exist_ok=True)
        self.c = sqlite3.connect(caminho, check_same_thread=False)
        if caminho != ":memory:":
            os.chmod(caminho, 0o600)
        self.c.row_factory = sqlite3.Row
        self.t = threading.RLock()
        with self.t, self.c:
            self.c.executescript("""
                create table if not exists varredura(id integer primary key, quando real, dados text);
                create table if not exists aparelho(chave text primary key, nome text default '',
                    conhecido int default 0, inicial int, primeira real, ultima real, dados text);
                create table if not exists amostra(quando real, alvo text, ms real, perda real);
                create table if not exists sinal(quando real, dbm real);
                create table if not exists minha(bssid text primary key);
                create index if not exists ia on amostra(quando);
                create index if not exists isn on sinal(quando);""")

    def _q(self, sql, *a):
        with self.t:
            return [dict(r) for r in self.c.execute(sql, a)]

    def _x(self, sql, *a):
        with self.t, self.c:
            return self.c.execute(sql, a)

    def salvar_varredura(self, dados, quando=None):
        return self._x("insert into varredura(quando,dados) values(?,?)", quando or time.time(), json.dumps(dados)).lastrowid

    def varredura(self, id=None):
        r = self._q("select * from varredura where id=?", id) if id else \
            self._q("select * from varredura order by id desc limit 1")
        return {"id": r[0]["id"], "quando": r[0]["quando"], **json.loads(r[0]["dados"])} if r else None

    def varreduras(self):
        return self._q("select id,quando from varredura order by id desc limit 60")

    def registrar_aparelhos(self, lista, quando=None):
        quando = quando or time.time()
        with self.t:
            inicial = int(not self._q("select 1 from aparelho limit 1"))
            for a in lista:
                # equipamentos da própria rede dispensam confirmação
                certo = int(a["tipo"] in ("Este computador", "Roteador principal", "Modem da operadora"))
                self._x("""insert into aparelho(chave,conhecido,inicial,primeira,ultima,dados) values(?,?,?,?,?,?)
                    on conflict(chave) do update set ultima=excluded.ultima, dados=excluded.dados""",
                        a["chave"], certo, inicial, quando, quando, json.dumps(a))

    def aparelhos(self, desde):
        """`desde`: início da última varredura; quem não apareceu nela está ausente."""
        saida = []
        for r in self._q("select * from aparelho order by ultima desc"):
            estado = "conhecido" if r["conhecido"] else "a confirmar" if r["inicial"] else "novo"
            saida.append({**json.loads(r["dados"]), "apelido": r["nome"], "estado": estado,
                          "presente": r["ultima"] >= desde, "primeira": r["primeira"], "ultima": r["ultima"]})
        return saida

    def editar_aparelho(self, chave, nome, conhecido):
        return self._x("update aparelho set nome=?, conhecido=? where chave=?", nome, int(conhecido), chave).rowcount

    def minhas(self):
        return {r["bssid"] for r in self._q("select bssid from minha")}

    def marcar_minha(self, bssid, sim):
        self._x("insert or ignore into minha values(?)" if sim else "delete from minha where bssid=?", bssid)

    def amostrar(self, medidas, dbm, quando=None):
        quando = quando or time.time()
        with self.t, self.c:
            self.c.executemany("insert into amostra values(?,?,?,?)", [(quando, a, ms, p) for a, ms, p in medidas])
            if dbm is not None:
                self.c.execute("insert into sinal values(?,?)", (quando, dbm))

    def limpar(self):
        limite = time.time() - RETENCAO
        for t in ("amostra", "sinal", "varredura"):
            self._x(f"delete from {t} where quando<?", limite)

    def recentes(self, seg=1800):
        return self._q("select * from amostra where quando>?", time.time() - seg)

    def semana(self):
        """Latência média da internet por dia e hora local, nos últimos 7 dias."""
        dia = "strftime('%Y-%m-%d', quando, 'unixepoch', 'localtime')"
        return self._q(f"""select {dia} dia, cast(strftime('%H', quando, 'unixepoch', 'localtime') as int) hora,
                           avg(ms) ms, avg(perda) perda from amostra where alvo='internet'
                           and {dia} > strftime('%Y-%m-%d', 'now', 'localtime', '-7 days') group by 1, 2""")

    def serie(self, horas, pontos=240):
        ini = time.time() - horas * 3600
        passo = max(1, horas * 3600 / pontos)
        am = self._q("""select alvo, avg(quando) t, avg(ms) ms, avg(perda) perda from amostra where quando>?
                        group by alvo, cast((quando-?)/? as int) order by t""", ini, ini, passo)
        si = self._q("""select avg(quando) t, avg(dbm) v from sinal where quando>?
                        group by cast((quando-?)/? as int) order by t""", ini, ini, passo)
        return {"ini": ini, "fim": time.time(), "passo": max(passo, 30), "latencia": am, "sinal": si}
