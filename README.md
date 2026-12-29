# Wi-Fi Painel

Painel local para Linux que escaneia o Wi-Fi, lista os aparelhos da rede, acompanha a latência e dá dicas para melhorar a conexão. Usa só Python e HTML/CSS/JavaScript, sem dependências para instalar com `pip` ou `npm`.

![Painel com dados fictícios](docs/painel.png)

## O que mostra

- **Caminho até a internet**: mostra se a lentidão começa no Wi-Fi, no modem ou na operadora.
- **Canais mais livres** em barras, e um **mapa 3D** com as redes que ocupam o mesmo espaço que a sua.
- **Calendário de calor** com os horários em que a internet piora.
- **Dicas** baseadas nas medições: sobreposição de canais, sinal fraco, segurança fraca, instabilidade no Wi-Fi ou na operadora.
- **Aparelhos na rede**, com nomes que você define e aviso quando aparece um novo.
- **Gráficos** de latência e sinal em 1 hora, 24 horas ou 7 dias.
- **Histórico** de varreduras, para comparar antes e depois de uma mudança.

## Como usar

Precisa de Linux, Python 3.9 ou mais novo, `iw`, NetworkManager (`nmcli`), `iproute2`, `ping` e `tracepath` (iputils). São opcionais o `avahi`, para descobrir nomes, e o `hwdata`, para identificar fabricantes.

```sh
python3 wifi_painel.py
```

O navegador abre em `http://127.0.0.1:8765`. Cada varredura leva pouco mais de um minuto. Não precisa de root.

| Opção | Para que serve |
|---|---|
| `--demo` | Mostra dados fictícios, sem medir nada |
| `--porta 8766` | Usa outra porta |
| `--intervalo 60` | Segundos entre as medições de latência (padrão: 30) |
| `--destino 9.9.9.9` | Endereço usado para medir a internet (padrão: 1.1.1.1); `''` desliga |
| `--nao-abrir` | Não abre o navegador |

Se você tem outro roteador em casa, como o modem da operadora, marque **É minha** na tabela de redes para receber dicas sobre ele.

## Privacidade

- O painel só aceita conexões do próprio computador e recusa pedidos vindos de outros sites.
- Os dados ficam em `~/.local/share/wifi-painel/dados.db` por 30 dias; os aparelhos, até você apagar o arquivo.
- O único tráfego para a internet é o `ping` e o `tracepath` até o `--destino`.
- O programa não altera nada no roteador nem nos aparelhos.

**Use só em redes suas ou com autorização.** A busca de aparelhos envia pings e testa 10 portas comuns em cada um, na rede local (até 1022 endereços) e, se houver, na rede do modem.

## Limites

- As medições valem para o lugar onde o computador está.
- Um computador parado não descobre a posição física dos roteadores. A profundidade do mapa só separa as redes.
- Aparelhos em repouso, que bloqueiam ping ou em redes isoladas podem não aparecer.
- O tipo do aparelho é um palpite feito pelo nome, fabricante e portas abertas.

## Desenvolvimento

```sh
python3 -m unittest
```

| Arquivo | Conteúdo |
|---|---|
| `painel/wifi.py` | Leitura das redes |
| `painel/rede.py` | Aparelhos e latência |
| `painel/dicas.py` | Regras das dicas |
| `painel/banco.py` | Histórico em SQLite |
| `painel/servidor.py` | Servidor local e API |
| `web/` | Página, mapa e gráficos |

## Licença

[MIT](LICENSE)
