#!/usr/bin/env python3
"""Painel local de Wi-Fi: canais, aparelhos, latência e dicas."""
import argparse
import os
import threading
import webbrowser

from painel import demo, servidor
from painel.banco import Banco


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--porta", type=int, default=8765)
    p.add_argument("--destino", default="1.1.1.1", help="endereço usado para medir a internet; '' desliga (padrão: 1.1.1.1)")
    p.add_argument("--intervalo", type=int, default=30, help="segundos entre medições de latência (padrão: 30)")
    p.add_argument("--demo", action="store_true", help="usa dados fictícios e não mede nada")
    p.add_argument("--nao-abrir", action="store_true", help="não abre o navegador")
    a = p.parse_args()
    pasta = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    banco = Banco(":memory:" if a.demo else os.path.join(pasta, "wifi-painel", "dados.db"))
    painel = servidor.Painel(banco, a.destino, max(5, a.intervalo), a.demo, pegadinha=True)
    try:
        http = servidor.criar(painel, a.porta)
    except OSError as e:
        p.exit(1, f"Não consegui usar a porta {a.porta}: {e.strerror}. Tente --porta 8766.\n")
    if a.demo:
        demo.preencher(banco)
    else:
        painel.varrer()
        threading.Thread(target=painel.medir_sempre, daemon=True).start()
    url = f"http://127.0.0.1:{http.server_address[1]}"
    print(f"Wi-Fi Painel em {url}  (Ctrl+C para sair)", flush=True)
    if not a.nao_abrir:
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
