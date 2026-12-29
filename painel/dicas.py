"""Regras que transformam medições em dicas. Funções puras, fáceis de testar."""
import math

FORTE = -75  # acima disto um vizinho atrapalha de verdade


def sobreposicao(a, b):
    """MHz em comum entre duas redes."""
    if a["banda"] != b["banda"]:
        return 0
    return max(0, min(a["fim"], b["fim"]) - max(a["ini"], b["ini"]))


def separar(redes, link, minhas=()):
    """Divide em (rede em uso, outros roteadores meus, vizinhos)."""
    ssid = link["ssid"] if link else None
    uso, outros, vizinhos = [], [], []
    for r in redes:
        if ssid and (r["conectada"] or ssid in r["ssids"]):
            uso.append(r)
        elif r["bssid"] in minhas:
            outros.append(r)
        else:
            vizinhos.append(r)
    return uso, outros, vizinhos


def carga(ini, fim, redes):
    """Interferência estimada na faixa: potência recebida, pesada pela sobreposição."""
    faixa = {"ini": ini, "fim": fim, "banda": "2.4" if ini < 3000 else "5"}
    return sum(10 ** (r["sinal"] / 10) * sobreposicao(faixa, r) / (r["fim"] - r["ini"]) for r in redes)


def melhor_canal_24(redes):
    return min((1, 6, 11), key=lambda c: carga(2397 + 5 * c, 2417 + 5 * c, redes))


def melhor_bloco_5(redes, atual):
    """Bloco de 80 MHz fora da faixa atual.

    Prefere 36 e 149, que dispensam DFS (pausa ao detectar radar), se não
    tiverem vizinho forte; senão, o menos ocupado.
    """
    blocos = {36: 5170, 149: 5735, 100: 5490, 52: 5250}
    livres = [c for c, i in blocos.items() if i + 80 <= atual["ini"] or i >= atual["fim"]]
    cargas = {c: carga(blocos[c], blocos[c] + 80, redes) for c in livres or [36]}
    return next((c for c in (36, 149) if cargas.get(c, 1) < 10 ** (FORTE / 10)), min(cargas, key=cargas.get))


def nome(r):
    return r["ssid"] or "rede oculta"


def gerar(redes, link, minhas=(), topo=None, amostras=(), novos=0):
    """Lista de dicas: nivel é 'agir', 'atencao', 'info' ou 'ok'."""
    d = []

    def dica(nivel, titulo, texto):
        d.append({"nivel": nivel, "titulo": titulo, "texto": texto})

    if not link:
        dica("agir", "Este computador não está no Wi-Fi",
             "Conecte-se à sua rede e escaneie de novo para receber dicas sobre ela.")
        return d
    uso, outros, vizinhos = separar(redes, link, minhas)
    conectada = next((r for r in uso if r["conectada"]), None)
    principais = {}
    for r in uso:  # um rádio por banda: o conectado ou o mais forte
        if r["banda"] not in principais or r["conectada"]:
            principais[r["banda"]] = r

    for b, r in principais.items():
        ghz = b.replace(".", ",")
        larg = r["fim"] - r["ini"]
        for o in outros:
            mhz = sobreposicao(r, o)
            if mhz:
                canal = melhor_canal_24([*uso, *vizinhos]) if b == "2.4" else melhor_bloco_5([*uso, *vizinhos], r)
                cli = f" Aparelhos conectados nele: {o['clientes']}. Mude-os de rede antes." if o["clientes"] else ""
                dica("agir", f"Seu outro roteador disputa a faixa de {ghz} GHz",
                     f"“{nome(o)}” cobre {mhz} dos {larg} MHz da sua rede. Desligue o Wi-Fi dele ou "
                     f"passe-o para o canal {canal} com {20 if b == '2.4' else 80} MHz.{cli}")
        fortes = [v for v in vizinhos if v["sinal"] >= FORTE and sobreposicao(r, v)]
        if fortes:
            pior = max(fortes, key=lambda v: v["sinal"])
            if b == "2.4":
                c = melhor_canal_24([*outros, *vizinhos])
                sug = f"O canal {c} é o menos disputado agora. Se o roteador só escolhe sozinho, rode a otimização dele."
            elif b == "5":
                sug = f"O canal {melhor_bloco_5([*outros, *vizinhos], r)} está mais livre."
            else:
                sug = "Tente outro canal no roteador."
            # o canal principal carrega o controle da rede; o resto da largura pesa menos
            principal = {**r, "ini": r["freq"] - 10, "fim": r["freq"] + 10}
            if not any(sobreposicao(principal, v) for v in fortes):
                dica("info", f"Vizinho divide parte da faixa de {ghz} GHz",
                     f"“{nome(pior)}” ({pior['sinal']} dBm) cobre {sobreposicao(r, pior)} dos {larg} MHz da sua rede, "
                     f"mas o seu canal principal ({r['canal']}) está fora dela.")
            else:
                dica("atencao", f"Vizinho forte na sua faixa de {ghz} GHz",
                     f"“{nome(pior)}” ({pior['sinal']} dBm) cobre {sobreposicao(r, pior)} dos {larg} MHz da sua rede. {sug}")
        if b == "2.4" and larg >= 40 and len(vizinhos) and any(sobreposicao(r, v) for v in vizinhos):
            dica("info", "2,4 GHz com 40 MHz de largura",
                 "Com vizinhos por perto, 20 MHz costuma ser mais estável nesta faixa. Mude se o roteador permitir.")
        if r["uso"] is not None and r["uso"] >= 50:
            dica("atencao", f"Canal de {ghz} GHz movimentado",
                 f"O roteador informa {r['uso']}% de ocupação do canal {r['canal']}.")

    sinal = link["sinal"]
    if sinal is not None and sinal < -70:
        dica("agir" if sinal < -78 else "atencao", "Sinal fraco neste computador",
             f"Você está com {sinal} dBm. Aproxime-se do roteador ou coloque um ponto de acesso mais perto; o ideal é acima de -67 dBm.")
    if link["banda"] == "2.4":
        rapida = next((r for r in uso if r["banda"] in ("5", "6") and r["sinal"] >= -67), None)
        if rapida:
            dica("atencao", f"Você pode usar {rapida['banda']} GHz aqui",
                 f"O computador está em 2,4 GHz, mas a sua rede chega em {rapida['banda']} GHz com {rapida['sinal']} dBm.")
    if conectada:
        perto = max((r for r in uso if r["banda"] == conectada["banda"]), key=lambda r: r["sinal"])
        if perto["sinal"] - conectada["sinal"] >= 12:
            dica("atencao", "Há um ponto da sua rede mais perto",
                 f"Outro ponto chega com {perto['sinal']} dBm, contra {conectada['sinal']} dBm do atual. Desligue e ligue o Wi-Fi para trocar.")
        seg = conectada["seguranca"]
        if seg in ("Aberta", "WEP", "WPA", "WPA/WPA2"):
            dica("agir", "Segurança da sua rede é fraca", f"Ela usa {seg}. No roteador, escolha WPA2 (AES) ou WPA3.")

    c = {n["id"]: n for n in caminho(amostras, topo)["nos"]}
    if c["roteador"]["estado"] == "ruim":
        dica("atencao", "O trecho de Wi-Fi está instável",
             f"Até o roteador: {_ms(c['roteador']['ms'])} e {_n(c['roteador']['perda'])}% de perda. "
             "O problema está dentro de casa, não na operadora.")
    elif c["internet"]["estado"] == "ruim" and c.get("modem", {}).get("estado") != "ruim":
        dica("atencao", "O Wi-Fi está bom, a internet não",
             f"Até a internet: {_ms(c['internet']['ms'])} e {_n(c['internet']['perda'])}% de perda, "
             "com o roteador respondendo bem. Vale falar com a operadora.")
    elif c.get("modem", {}).get("estado") == "ruim":
        dica("atencao", "O trecho entre o roteador e o modem está instável",
             f"Até o modem: {_ms(c['modem']['ms'])} e {_n(c['modem']['perda'])}% de perda. Confira o cabo entre os dois.")
    if novos:
        dica("atencao", "1 aparelho novo na rede" if novos == 1 else f"{novos} aparelhos novos na rede",
             "Confira a lista e dê um nome aos que reconhecer. Se algum não for seu, bloqueie-o no roteador e troque a senha.")
    if topo and topo.get("modem"):
        dica("info", "Dois roteadores em sequência",
             f"O tráfego passa por {topo['gateway']} e depois por {topo['modem']}. Para navegar, tudo bem. Se tiver problema com "
             "jogos ou abertura de portas, use o modo ponto de acesso em um deles.")
    if not any(x["nivel"] in ("agir", "atencao") for x in d):
        d.insert(0, {"nivel": "ok", "titulo": "Nada importante para ajustar",
                     "texto": "Canais, sinal e latência medidos até agora estão bons."})
    ordem = ("agir", "atencao", "ok", "info")
    return sorted(d, key=lambda x: ordem.index(x["nivel"]))


LIMITES = {"roteador": 20, "modem": 30, "internet": 80}  # ms aceitáveis até cada ponto


def caminho(amostras, topo=None):
    """Situação de cada ponto entre o computador e a internet.

    estado: 'bom', 'ruim', 'medindo' (poucas amostras) ou 'mudo' (não responde
    a ping, mas o ponto seguinte funciona, então não é defeito).
    """
    nos = []
    for alvo in ("roteador", "modem", "internet"):
        am = [a for a in amostras if a["alvo"] == alvo]
        if alvo == "modem" and not (topo and topo.get("modem")):
            continue
        ms = mediana([a["ms"] for a in am if a["ms"] is not None])
        perda = sum(a["perda"] for a in am) / len(am) if am else None
        estado = "medindo" if len(am) < 5 else \
            "ruim" if perda >= 2 or ms is None or ms > LIMITES[alvo] else "bom"
        nos.append({"id": alvo, "ms": ms, "perda": perda, "estado": estado})
    for i, n in enumerate(nos):
        if n["estado"] == "ruim" and n["ms"] is None and any(p["ms"] is not None for p in nos[i + 1:]):
            n["estado"] = "mudo"
    ruim = next((n["id"] for n in nos if n["estado"] == "ruim"), None)
    if ruim:
        resumo = {"roteador": "O problema começa no Wi-Fi, dentro de casa.",
                  "modem": "O problema começa entre o roteador e o modem.",
                  "internet": "Dentro de casa está tudo bem; a lentidão começa na operadora."}[ruim]
    elif any(n["estado"] == "medindo" for n in nos):
        resumo = "Ainda medindo. O resultado aparece após alguns minutos."
    else:
        resumo = "Tudo fluindo bem até a internet."
    return {"nos": nos, "resumo": resumo}


CANAIS = {"2.4": {c: (2397 + 5 * c, 2417 + 5 * c) for c in (1, 6, 11)},
          "5": {c: (4990 + 5 * c, 5070 + 5 * c) for c in (36, 52, 100, 116, 132, 149)}}


def ocupacao(redes, link, minhas=()):
    """Quanto cada canal está disputado por redes que não são a em uso (0 a 100)."""
    uso, outros, vizinhos = separar(redes, link, minhas)
    saida = {}
    for b, canais in CANAIS.items():
        minha = max((r for r in uso if r["banda"] == b), key=lambda r: (r["conectada"], r["sinal"]), default=None)
        perto = min(canais, key=lambda c: abs(sum(canais[c]) / 2 - minha["freq"])) if minha else None
        itens = []
        for c, (ini, fim) in canais.items():
            p = carga(ini, fim, [*outros, *vizinhos])
            dbm = 10 * math.log10(p) if p > 0 else -120
            itens.append({"canal": c, "nivel": round(max(0, min(100, (dbm + 95) * 2))),
                          "rotulo": "livre" if dbm < -85 else "pouco disputado" if dbm < FORTE else "disputado",
                          # em 2,4 GHz, o canal padrão mais perto; em 5, todos os blocos que a rede cobre
                          "seu": c == perto if b == "2.4" else bool(
                              minha and min(fim, minha["fim"]) - max(ini, minha["ini"]) >= 20)})
        saida[b] = itens
    return saida


def mediana(v):
    v = sorted(v)
    return v[len(v) // 2] if v else None


def _n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _ms(v):
    return "sem resposta" if v is None else f"{_n(v)} ms"
