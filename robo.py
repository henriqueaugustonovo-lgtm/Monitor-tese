#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Robô de teses tributárias
=========================

Roda sozinho no GitHub a cada 30 minutos. Busca decisões e notícias
tributárias (STF, STJ, CARF, Receita, reforma tributária e portais
jurídicos), dá uma nota para cada uma conforme as palavras de
config/termos.txt e publica tudo no site "Radar de teses tributárias"
(pasta site/, hospedada de graça no GitHub Pages).

  * nota alta  -> aparece no site com o carimbo "Tese forte"
                  (e, se você ligar, chega um aviso no seu WhatsApp)
  * nota média -> aparece no site
  * nota baixa -> é descartada

Usa só Python puro: não precisa instalar nada.
"""

import hashlib
import html
import json
import os
import re
import sys
import time
import traceback
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

PASTA = os.path.dirname(os.path.abspath(__file__))
PASTA_CONFIG = os.path.join(PASTA, "config")
ARQ_ESTADO = os.path.join(PASTA, "dados", "estado.json")
ARQ_SITE = os.path.join(PASTA, "site", "dados.json")

FUSO = timezone(timedelta(hours=-3), "Brasília")  # sem horário de verão desde 2019
AGENTE = "Mozilla/5.0 (compatible; RadarTesesTributarias/1.0)"
DIAS_MEMORIA = 30        # por quanto tempo o robô lembra do que já viu
IDADE_MAXIMA_DIAS = 7    # notícia mais velha que isso é ignorada
MAX_NO_SITE = 800

AJUSTES_PADRAO = {
    "nota_alerta": 8,
    "nota_resumo": 4,
    "dias_no_site": 90,
    "dias_busca": 2,
    "horario_resumo": 8,
    "max_alertas_por_rodada": 3,
}

# Opcional: avisos no WhatsApp pelo CallMeBot (grátis). Se os dois segredos
# não estiverem preenchidos no GitHub, o robô só atualiza o site.
WHATS_NUMERO = os.environ.get("WHATSAPP_NUMERO", "").strip()
WHATS_CHAVE = os.environ.get("WHATSAPP_APIKEY", "").strip()
SITE_URL = os.environ.get("SITE_URL", "").strip()


def agora():
    return datetime.now(FUSO)


# ----------------------------------------------------------------------
# Texto
# ----------------------------------------------------------------------

def normalizar(texto):
    """Minúsculas e sem acento, para 'Contribuição' casar com 'contribuicao'."""
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto.lower()).strip()


def limpar_html(texto):
    texto = re.sub(r"<[^>]+>", " ", texto or "")
    return re.sub(r"\s+", " ", html.unescape(texto)).strip()


def chave(texto):
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:12]


# ----------------------------------------------------------------------
# Configuração (arquivos da pasta config/)
# ----------------------------------------------------------------------

def ler_linhas(nome):
    caminho = os.path.join(PASTA_CONFIG, nome)
    if not os.path.exists(caminho):
        return []
    linhas = []
    with open(caminho, encoding="utf-8-sig") as f:
        for linha in f:
            linha = linha.strip()
            if linha and not linha.startswith("#"):
                linhas.append(linha)
    return linhas


def ler_fontes():
    fontes, nomes = [], set()
    for arquivo, tipo in (("buscas.txt", "busca"), ("feeds.txt", "feed")):
        for linha in ler_linhas(arquivo):
            if "|" not in linha:
                print(f"[aviso] {arquivo}: linha sem '|' foi ignorada: {linha}")
                continue
            nome, valor = (p.strip() for p in linha.split("|", 1))
            if not nome or not valor:
                continue
            if nome in nomes:
                print(f"[aviso] {arquivo}: nome repetido '{nome}', só vale o primeiro")
                continue
            nomes.add(nome)
            fontes.append({"nome": nome, "tipo": tipo, "valor": valor})
    return fontes


def ler_ajustes():
    ajustes = dict(AJUSTES_PADRAO)
    for linha in ler_linhas("ajustes.txt"):
        if "=" not in linha:
            continue
        nome, valor = (p.strip() for p in linha.split("=", 1))
        valor = valor.split("#", 1)[0].strip()
        if nome in ajustes:
            try:
                ajustes[nome] = int(valor)
            except ValueError:
                print(f"[aviso] ajustes.txt: '{nome}' precisa ser um número inteiro")
    return ajustes


def compilar_termo(termo):
    """'repercussão geral' -> regex sem acento; 'tribut*' pega as variações;
    're:...' é uma expressão regular escrita à mão (para quem souber)."""
    if termo.lower().startswith("re:"):
        return re.compile(termo[3:].strip())
    t = normalizar(termo)
    prefixo = t.endswith("*")
    t = t.rstrip("*").strip()
    partes = [re.escape(p) for p in re.split(r"[\s\-/]+", t) if p]
    if not partes:
        raise re.error("termo vazio")
    padrao = r"[\s\-/]+".join(partes)
    return re.compile(r"\b" + padrao + (r"\w*" if prefixo else r"\b"))


def ler_termos():
    termos = {"tributo": [], "sinal": [], "ignorar": []}
    secao = None
    for linha in ler_linhas("termos.txt"):
        m = re.fullmatch(r"\[(\w+)\]", linha)
        if m:
            secao = normalizar(m.group(1))
            if secao not in termos:
                print(f"[aviso] termos.txt: seção desconhecida [{m.group(1)}]")
                secao = None
            continue
        if secao is None:
            continue
        if "re:" in linha.lower():
            # numa expressão re: o "|" faz parte dela; aí só vale " | " com espaços como separador
            partes = [p.strip() for p in re.split(r"\s+\|\s+", linha)]
        else:
            partes = [p.strip() for p in linha.split("|")]
        peso = 0
        if secao == "sinal":
            if len(partes) < 2:
                print(f"[aviso] termos.txt: faltou 'peso | palavra' em: {linha}")
                continue
            try:
                peso = int(partes[0])
            except ValueError:
                print(f"[aviso] termos.txt: peso inválido em: {linha}")
                continue
            partes = partes[1:]
        termo = partes[0]
        rotulo = partes[1] if len(partes) > 1 and partes[1] else termo.rstrip("*").strip()
        try:
            rx = compilar_termo(termo)
        except re.error as erro:
            print(f"[aviso] termos.txt: não entendi '{termo}' ({erro})")
            continue
        termos[secao].append({"peso": peso, "rx": rx, "rotulo": rotulo})
    return termos


# ----------------------------------------------------------------------
# Nota de cada notícia
# ----------------------------------------------------------------------

def avaliar(item, termos):
    texto = normalizar(f"{item['titulo']} {item.get('resumo', '')}")
    if any(t["rx"].search(texto) for t in termos["ignorar"]):
        return 0, []
    if not any(t["rx"].search(texto) for t in termos["tributo"]):
        return 0, []
    achados = [t for t in termos["sinal"] if t["rx"].search(texto)]
    nota = sum(t["peso"] for t in achados)
    motivos = []
    for t in sorted(achados, key=lambda t: (-t["peso"], -len(t["rotulo"]))):
        rotulo = t["rotulo"]
        # não repete: se já tem "nova tese", não precisa mostrar "tese"
        if t["peso"] > 0 and not any(normalizar(rotulo) in normalizar(m) for m in motivos):
            motivos.append(rotulo)
    return nota, motivos[:4]


# ----------------------------------------------------------------------
# Busca nas fontes
# ----------------------------------------------------------------------

def baixar(url, timeout=25):
    pedido = urllib.request.Request(url, headers={
        "User-Agent": AGENTE,
        "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, */*;q=0.8",
    })
    with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
        return resposta.read()


def url_da_busca(busca, dias):
    consulta = f"{busca} when:{dias}d"
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": consulta, "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"})


def nome_local(tag):
    return str(tag).rsplit("}", 1)[-1].lower()


def filho(elemento, *nomes):
    for c in elemento:
        if nome_local(c.tag) in nomes:
            return c
    return None


def texto_de(elemento):
    if elemento is None:
        return ""
    return "".join(elemento.itertext()).strip()


def ler_data(texto):
    texto = (texto or "").strip()
    if not texto:
        return None
    try:
        data = parsedate_to_datetime(texto)
    except (TypeError, ValueError, IndexError):
        try:
            data = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        except ValueError:
            return None
    if data.tzinfo is None:
        data = data.replace(tzinfo=timezone.utc)
    return data.astimezone(FUSO)


def ler_feed(conteudo, fonte):
    """Lê RSS 2.0, RSS 1.0 ou Atom e devolve a lista de notícias."""
    raiz = ET.fromstring(conteudo)
    itens = []
    for el in raiz.iter():
        tipo = nome_local(el.tag)
        if tipo not in ("item", "entry"):
            continue
        titulo = limpar_html(texto_de(filho(el, "title")))
        link = ""
        for c in el:
            if nome_local(c.tag) == "link":
                if c.get("href") and c.get("rel", "alternate") == "alternate":
                    link = c.get("href").strip()
                    break
                if not link:
                    link = (c.get("href") or texto_de(c)).strip()
        resumo = limpar_html(texto_de(filho(el, "description", "summary", "encoded", "content")))
        data = ler_data(texto_de(filho(el, "pubdate", "published", "updated", "date")))
        veiculo = texto_de(filho(el, "source")) or fonte["nome"]
        if veiculo and titulo.endswith(" - " + veiculo):
            titulo = titulo[: -len(veiculo) - 3].strip()
        if titulo and link.startswith("http"):
            itens.append({"titulo": titulo, "link": link, "resumo": resumo[:600],
                          "data": data, "veiculo": veiculo, "fonte": fonte["nome"]})
    return itens


def buscar_fonte(fonte, dias):
    url = url_da_busca(fonte["valor"], dias) if fonte["tipo"] == "busca" else fonte["valor"]
    return ler_feed(baixar(url), fonte)


def buscar_tudo(fontes, dias):
    """Busca todas as fontes ao mesmo tempo (5 por vez). Devolve [(itens, erro)]."""
    def tarefa(fonte):
        try:
            return buscar_fonte(fonte, dias), None
        except Exception as erro:  # uma fonte fora do ar não derruba as outras
            return [], f"{type(erro).__name__}: {erro}"
    with ThreadPoolExecutor(max_workers=5) as executor:
        return list(executor.map(tarefa, fontes))


# ----------------------------------------------------------------------
# Memória do robô (dados/estado.json) e dados do site (site/dados.json)
# ----------------------------------------------------------------------

def estado_inicial():
    return {"versao": 2, "ligado_em": None, "ultima_rodada": None,
            "ultimo_resumo": None, "vistos": {}, "fontes": {}}


def ler_json(caminho, padrao):
    try:
        with open(caminho, encoding="utf-8") as f:
            dados = json.load(f)
        padrao.update(dados)
    except FileNotFoundError:
        pass
    except json.JSONDecodeError:
        print(f"[aviso] {os.path.relpath(caminho, PASTA)} estava estragado; começando do zero")
    return padrao


def gravar_json(caminho, dados, **opcoes):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    temporario = caminho + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, **opcoes)
        f.write("\n")
    os.replace(temporario, caminho)


def salvar_estado(estado):
    limite = (agora() - timedelta(days=DIAS_MEMORIA)).strftime("%Y-%m-%d")
    estado["vistos"] = {k: v for k, v in estado["vistos"].items() if v >= limite}
    gravar_json(ARQ_ESTADO, estado, indent=1, sort_keys=True)


def situacao_fontes(estado, fontes):
    ok, fora, nunca = [], [], []
    for fonte in fontes:
        st = estado["fontes"].get(fonte["nome"], {})
        if st.get("falhas", 0) == 0 and st.get("ja_funcionou"):
            ok.append(fonte["nome"])
        elif st.get("ja_funcionou"):
            fora.append(fonte["nome"])
        elif st:
            nunca.append(fonte["nome"])
    return ok, fora, nunca


def salvar_site(itens, estado, fontes, ajustes, momento):
    corte = (momento - timedelta(days=ajustes["dias_no_site"])).isoformat(timespec="seconds")
    itens = [i for i in itens if (i.get("data") or i["achado_em"]) >= corte]
    itens.sort(key=lambda i: (i.get("data") or i["achado_em"]), reverse=True)
    ok, fora, nunca = situacao_fontes(estado, fontes)
    gravar_json(ARQ_SITE, {
        "atualizado_em": momento.isoformat(timespec="seconds"),
        "ligado_em": estado.get("ligado_em"),
        "nota_alerta": ajustes["nota_alerta"],
        "dias_no_site": ajustes["dias_no_site"],
        "fontes": {"total": len(fontes), "ok": len(ok), "com_problema": fora, "sem_resposta": nunca},
        "itens": itens[:MAX_NO_SITE],
    }, separators=(",", ":"))


# ----------------------------------------------------------------------
# WhatsApp (opcional, pelo CallMeBot)
# ----------------------------------------------------------------------

def whatsapp_ligado():
    return bool(WHATS_NUMERO and WHATS_CHAVE)


def whatsapp(texto):
    """Manda uma mensagem pro seu próprio WhatsApp. Nunca imprime a chave no registro."""
    if not whatsapp_ligado():
        return False
    numero = "+" + re.sub(r"\D", "", WHATS_NUMERO)
    url = "https://api.callmebot.com/whatsapp.php?" + urllib.parse.urlencode(
        {"phone": numero, "text": texto, "apikey": WHATS_CHAVE})
    try:
        resposta = baixar(url, timeout=40).decode("utf-8", "replace")
        if re.search(r"apikey is invalid|error", resposta, re.I) and not re.search(r"queued|sent", resposta, re.I):
            print("[whatsapp] o CallMeBot recusou: confira os segredos WHATSAPP_NUMERO e WHATSAPP_APIKEY")
            return False
        time.sleep(4)  # o CallMeBot não aceita mensagens muito seguidas
        return True
    except urllib.error.HTTPError as erro:
        print(f"[whatsapp] não saiu (HTTP {erro.code})")
    except Exception as erro:
        print(f"[whatsapp] não saiu ({type(erro).__name__})")
    return False


def texto_alerta(item):
    linhas = ["🔔 *Possível tese tributária*", "", item["titulo"]]
    linhas.append(", ".join(x for x in (item.get("veiculo"), data_curta(item.get("data"))) if x))
    if item.get("motivos"):
        linhas.append("Por que entrou: " + ", ".join(item["motivos"]))
    linhas += ["", item["link"]]
    if SITE_URL:
        linhas += ["", f"Radar completo: {SITE_URL}"]
    return "\n".join(linhas)


def data_curta(iso):
    if not iso:
        return ""
    return datetime.fromisoformat(iso).astimezone(FUSO).strftime("%d/%m às %H:%M")


# ----------------------------------------------------------------------
# Saúde das fontes
# ----------------------------------------------------------------------

def atualizar_saude(estado, fontes, resultados):
    nomes = {f["nome"] for f in fontes}
    estado["fontes"] = {k: v for k, v in estado["fontes"].items() if k in nomes}
    for fonte, (_, erro) in zip(fontes, resultados):
        st = estado["fontes"].setdefault(fonte["nome"], {"falhas": 0, "ja_funcionou": False})
        if erro is None:
            st.update(falhas=0, ja_funcionou=True, erro=None)
        else:
            print(f"[fonte com problema] {fonte['nome']}: {erro}")
            st["falhas"] = st.get("falhas", 0) + 1
            st["erro"] = erro[:200]


# ----------------------------------------------------------------------
# Rodada principal
# ----------------------------------------------------------------------

def rodar():
    fontes, termos, ajustes = ler_fontes(), ler_termos(), ler_ajustes()
    if not fontes:
        print("ERRO: nenhuma fonte em config/buscas.txt ou config/feeds.txt.")
        return 1

    estado = ler_json(ARQ_ESTADO, estado_inicial())
    site = ler_json(ARQ_SITE, {"itens": []})
    momento = agora()
    primeira = not estado.get("ligado_em")

    resultados = buscar_tudo(fontes, ajustes["dias_busca"])
    atualizar_saude(estado, fontes, resultados)

    hoje = momento.strftime("%Y-%m-%d")
    achado_em = momento.isoformat(timespec="seconds")
    limite_idade = momento - timedelta(days=IDADE_MAXIMA_DIAS)
    vistos = estado["vistos"]
    novos, total_novos = [], 0
    for itens, _ in resultados:
        for item in itens:
            k_link = chave(item["link"])
            k_titulo = chave(re.sub(r"[^\w ]", "", normalizar(item["titulo"])))
            if k_link in vistos or k_titulo in vistos:
                continue
            vistos[k_link] = vistos[k_titulo] = hoje
            total_novos += 1
            if item["data"] and item["data"] < limite_idade:
                continue
            nota, motivos = avaliar(item, termos)
            if nota < ajustes["nota_resumo"]:
                continue
            novos.append({
                "id": k_link, "titulo": item["titulo"], "link": item["link"],
                "veiculo": item["veiculo"], "fonte": item["fonte"],
                "data": item["data"].isoformat(timespec="seconds") if item["data"] else None,
                "achado_em": achado_em, "nota": nota, "motivos": motivos,
                "forte": nota >= ajustes["nota_alerta"],
            })
    novos.sort(key=lambda x: (x["nota"], x.get("data") or ""), reverse=True)

    alertas = 0
    if primeira:
        estado["ligado_em"] = achado_em
        if momento.hour >= ajustes["horario_resumo"]:
            estado["ultimo_resumo"] = hoje
    if whatsapp_ligado() and not estado.get("whatsapp_ligado_em"):
        # Primeira mensagem no WhatsApp (na primeira rodada ou quando o WhatsApp for ligado depois)
        if whatsapp("✅ *Radar de teses tributárias ligado no seu WhatsApp!*\n\n"
                    "Quando aparecer uma tese forte, eu aviso aqui. "
                    f"Todo dia às {ajustes['horario_resumo']}h mando um resumo curto."
                    + (f"\n\nTudo o que eu achar fica em: {SITE_URL}" if SITE_URL else "")):
            estado["whatsapp_ligado_em"] = achado_em
            if momento.hour >= ajustes["horario_resumo"]:
                estado["ultimo_resumo"] = hoje
    if whatsapp_ligado() and not primeira:
        for item in novos:
            if item["forte"] and alertas < ajustes["max_alertas_por_rodada"]:
                if whatsapp(texto_alerta(item)):
                    alertas += 1

    ja_no_site = {i["id"] for i in novos}
    itens_site = novos + [i for i in site.get("itens", []) if i.get("id") not in ja_no_site]

    if (whatsapp_ligado() and not primeira and momento.hour >= ajustes["horario_resumo"]
            and estado.get("ultimo_resumo") != hoje):
        desde = (momento - timedelta(hours=24)).isoformat(timespec="seconds")
        do_dia = [i for i in itens_site if i["achado_em"] >= desde]
        fortes = sum(1 for i in do_dia if i.get("forte"))
        if do_dia:
            texto = (f"☀️ *Radar de teses* — nas últimas 24 horas entraram {len(do_dia)} "
                     f"{'notícia' if len(do_dia) == 1 else 'notícias'}, "
                     f"{fortes} com cara de tese forte.")
        else:
            texto = "☀️ *Radar de teses* — nada novo com cara de tese nas últimas 24 horas."
        if SITE_URL:
            texto += f"\n\n{SITE_URL}"
        whatsapp(texto)
        estado["ultimo_resumo"] = hoje

    estado["ultima_rodada"] = achado_em
    salvar_estado(estado)
    salvar_site(itens_site, estado, fontes, ajustes, momento)

    ok = sum(1 for _, erro in resultados if erro is None)
    fortes = sum(1 for i in novos if i["forte"])
    print(f"Fontes ok: {ok}/{len(fontes)} · notícias novas: {total_novos} · "
          f"entraram no site: {len(novos)} ({fortes} fortes) · avisos no WhatsApp: {alertas}")
    return 0


def main():
    try:
        return rodar()
    except Exception:
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
