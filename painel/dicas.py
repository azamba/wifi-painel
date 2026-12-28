"""Regras que transformam medições em dicas. Funções puras, fáceis de testar."""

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
                c = melhor_canal_24(vizinhos)
                sug = f"O canal {c} é o menos disputado agora. Se o roteador só escolhe sozinho, rode a otimização dele."
            elif b == "5":
                sug = f"O canal {melhor_bloco_5(vizinhos, r)} está mais livre."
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

    gw = [a for a in amostras if a["alvo"] == "roteador"]
    net = [a for a in amostras if a["alvo"] == "internet"]
    if len(gw) >= 5:
        lat = mediana([a["ms"] for a in gw if a["ms"] is not None])
        perda = sum(a["perda"] for a in gw) / len(gw)
        ruim = perda >= 2 or lat is None or lat > 20
        if ruim:
            dica("atencao", "O trecho de Wi-Fi está instável",
                 f"Até o roteador: {_ms(lat)} e {_n(perda)}% de perda. O problema está dentro de casa, não na operadora.")
        elif len(net) >= 5:
            ln = mediana([a["ms"] for a in net if a["ms"] is not None])
            pn = sum(a["perda"] for a in net) / len(net)
            if pn >= 2 or ln is None or ln > 80:
                dica("atencao", "O Wi-Fi está bom, a internet não",
                     f"Até a internet: {_ms(ln)} e {_n(pn)}% de perda, com o roteador respondendo bem. Vale falar com a operadora.")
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


def mediana(v):
    v = sorted(v)
    return v[len(v) // 2] if v else None


def _n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _ms(v):
    return "sem resposta" if v is None else f"{_n(v)} ms"
