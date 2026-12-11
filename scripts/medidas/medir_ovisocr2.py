"""OvisOCR2 e OvisOCR3 contra as páginas de referência do A/B: o leitor de página inteira, sem treino.

Medida avulsa, sem fase: o pedido (2026-11-20) era saber o que ganharíamos
pondo o OvisOCR2 (ATH-MaaS, 0,8B, Qwen3.5 pós-treinado para ler a página e
devolver Markdown) no programa, e treinando-o com a `training_data`. A resposta
dependia de número, e este script dá o número com a mesma régua do A/B
(`ocr_ab.medir_por_dominio`, prosa e notação em separado).

Dois passos, em dois intérpretes:

    # 1. ler — no Python do sistema (onde está o torch), com o transformers à parte:
    py -3.13 -m pip install --target <env> --no-deps transformers==5.23.0 tokenizers==0.23.3 accelerate
    set PYTHONPATH=<env>
    py -3.13 -c "from huggingface_hub import snapshot_download as s; s('ATH-MaaS/OvisOCR2', local_dir='<pesos>')"
    py -3.13 scripts/medidas/medir_ovisocr2.py ler <pdf> --paginas 237 --livro nunn --pesos <pesos>

    # 2. medir — no .venv (rapidfuzz e o core):
    .venv\\Scripts\\python.exe scripts/medidas/medir_ovisocr2.py medir

`ler` grava `livro_pNNN.md` (o Markdown do modelo) e `.json` (tamanho, tokens,
segundos) em `--saida`, uma página por vez, e pula a que já está lá — a página
leva meia hora em CPU, então o processo pode cair e recomeçar. O texto sai no
console enquanto é gerado. `medir` tira a marcação (títulos, `<img>`, a tabela
HTML fila a fila), compara com `--referencia/<livro>/pNNN.txt` e imprime três
variantes: `cru`; `figurinas` (a letra de peça inglesa antes de casa vira
figurina); `peca_igual` (toda figurina, dos dois lados, vira o mesmo símbolo —
o erro que sobra fora da identidade da peça).

Dois cuidados que custaram rodadas:

- os pesos não trazem `generation_config.json`, e sem ele o modelo não para
  no `<|im_end|>` (248046): abre outro turno (`<think></think>`) e repete a
  página até o teto de tokens. O `generate` recebe os dois fins de turno, e a
  leitura ainda é cortada no primeiro `<think>`;
- `python -I` ignora o `PYTHONPATH`, e o transformers à parte some.

O limpador segue a convenção da referência: tira o `\\text{}` das fórmulas em
que o modelo põe os lances, cola o número ao lance (`1. xf7` → `1.xf7`) e a
inicial ao sobrenome (`J. Bolbochan` → `J.Bolbochan`). Sem isso, convenção de
espaço contava como erro de leitura (a prosa do Yusupov p. 34 dava 10,98%).

**Medido em 2026-12-09** (200 dpi, CPU de 6 núcleos, bf16, sem os kernels de
atenção linear, que não há para Windows sem GPU), CER contra a produção da
rodada RG-18:

| página | prosa | notação | total | produção (prosa / notação / total) |
|---|---|---|---|---|
| Aagaard p30 | 0,41% | 15,06% | 5,21% | 0,51% / 2,30% / 1,10% |
| Nunn p237 | 8,51% | 24,94% | 15,54% | 0,00% / 0,00% / 0,00% |
| Yusupov p34 | 0,49% | 19,30% | 10,25% | 0,66% / 0,76% / 0,71% |
| Yusupov p47 | 0,00% | 14,35% | 2,03% | 1,73% / 0,00% / 1,49% |
| total | 1,58% | 18,89% | 7,47% | 0,91% / 0,91% / 0,91% |

**A prosa é melhor que a nossa em três das quatro páginas**; no Nunn, todo o
erro é a célula da tabela com duas linhas coladas sem espaço (`W: DrawB:
Draw`) e um `=/=` lido `==`. O layout sai certo: cabeçalho corrente e número de
página mantidos (a referência do p34 não tem o `33` do pé), a tabela de seis
filas em `<table>` com a estrutura certa, as duas colunas na ordem, o diagrama
como caixa e a legenda no lugar. **A figurina é o que falha, de dois jeitos**:
no Nunn e no p47 toda peça sai `♣` (o peão, `△`) — com `peca_igual`, notação
7,26% e 0,00% (o p47 tem ainda um `♠`) —; no Aagaard e no p34 o modelo põe
o lance em fórmula e **joga a figurina fora** (`$\\text{xc7!}$`, `57...xc4?`), e aí nem `peca_igual` recupera.
Casa, número e sinais saem certos. Velocidade: ~2 s por token; 599 a 1.147
tokens por página, de 15 a 24 minutos (o Yusupov inteiro, 541 páginas, leva 24
minutos no nosso caminho).

**OvisOCR3, medido em 2026-12-11** (mesma máquina, mesma régua; pesos
`ATH-MaaS/OvisOCR3`, que trazem o `generation_config.json` e os prompts em
`prompts/`; `ler ... --prompt <pesos>/prompts/document_markdown.txt
--saida preview_ocr/ovisocr3`):

| página | prosa | notação | total | `peca_igual` (notação / total) |
|---|---|---|---|---|
| Aagaard p30 | 0,51% | 15,90% | 5,55% | 3,56% / 1,51% |
| Nunn p237 | 0,18% | 17,68% | 7,67% | 0,00% / 0,10% |
| Yusupov p34 | 1,31% | 16,11% | 8,99% | 0,46% / 0,87% |
| Yusupov p47 | 0,00% | 14,83% | 2,10% | 1,44% / 0,20% |
| total | 0,41% | 16,27% | 5,80% | 1,31% / 0,72% |

**A prosa fica melhor que a nossa no total** (0,41% contra 0,91%): o erro da
tabela do Nunn some (a célula sai com espaço entre as linhas), e no p34 o único
erro de prosa é um `CHAPITRE` a mais. **A figurina continua sendo o que falha**,
agora de quatro jeitos, e nenhum dá a peça certa: no Nunn toda peça sai `♘`; no
p34, `♠`; no Aagaard, em fórmula com `\\exists` no lugar da peça
(`$\\exists x c7$`) e um `$\\underline{w}$`; no p47 sai figurina de verdade,
mas trocada em série (a dama `♖`, a torre `♘`, cavalo e bispo `♂`; o rei
certo). Fora a identidade da peça, o lance sai quase inteiro: com `peca_igual`,
0,72% no total, abaixo dos 0,91% da produção — o que sobra é `cl` por `c1`,
`6..f6`, o `w` do Aagaard. O limpador trata `\\exists`, `♠` e `♂` como o `♣`
(um coringa de peça) e cola `±` ao lance; os números do OvisOCR2 acima não
mudam com isso, salvo o `peca_igual` do p47. Velocidade igual: 599 a 1.037
tokens, de 14 a 24 minutos por página.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

PROMPT = ('\nExtract all readable content from the image in natural human reading order and output the '
          'result as a single Markdown document. For charts or images, represent them using an HTML image '
          'tag: <' + 'img src="images/bbox_{left}_{top}_{right}_{bottom}.jpg" />, where left, top, right, '
          'bottom are bounding box coordinates scaled to [0, 1000). Format formulas as LaTeX. Format tables '
          'as HTML: <table>...</table>. Transcribe all other text as standard Markdown. Preserve the original '
          'text without translation or paraphrasing.')
#: `<|im_end|>` e o `eos_token_id` do config: os dois fins de turno.
FINS_DE_TURNO = [248046, 248044]
SAIDA = Path("preview_ocr/ovisocr2")
REFERENCIA = Path("preview_ocr/referencia")
PASTAS_DE_REFERENCIA = {
    "aagaard": "aagaard_calculation",
    "nunn": "nunn_secrets_of_rook_endings",
    "yusupov": "yusupov_chess_evolution_1",
}
#: CER da produção na rodada 2026-11-25-1815 (RG-18): prosa, notação, total.
PRODUCAO = {
    "aagaard_p030": (0.0051, 0.0230, 0.0110), "nunn_p237": (0.0, 0.0, 0.0),
    "yusupov_p034": (0.0066, 0.0076, 0.0071), "yusupov_p047": (0.0173, 0.0, 0.0149),
}
FIGURINA = {"K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘"}
RE_PECA = re.compile(r"(?<![A-Za-z])([KQRBN])(?=[a-h]?[1-8]?x?[a-h][1-8])")


def ler(args: argparse.Namespace) -> int:
    import fitz
    import torch
    from PIL import Image
    from transformers import AutoModelForImageTextToText, AutoProcessor, TextStreamer

    args.saida.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    processor = AutoProcessor.from_pretrained(args.pesos)
    processor.image_processor.size = {"shortest_edge": 448 * 448, "longest_edge": args.max_pixels}
    model = AutoModelForImageTextToText.from_pretrained(args.pesos, dtype=torch.bfloat16)
    model.eval()
    print(f"carregado em {time.time() - t0:.1f}s, threads {torch.get_num_threads()}", flush=True)
    prompt = args.prompt.read_text(encoding="utf-8").strip() if args.prompt else PROMPT
    mensagens = [{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": prompt}]}]
    texto = processor.apply_chat_template(mensagens, tokenize=False, add_generation_prompt=True,
                                          enable_thinking=False)
    with fitz.open(args.pdf) as doc:
        for pagina in args.paginas:
            nome = f"{args.livro}_p{pagina:03d}"
            if (args.saida / f"{nome}.md").exists():
                print(f"{nome}: já feito", flush=True)
                continue
            pix = doc[pagina - 1].get_pixmap(dpi=args.dpi, colorspace=fitz.csRGB)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            entradas = processor(text=[texto], images=[img], return_tensors="pt")
            n_in = entradas["input_ids"].shape[1]
            print(f"{nome}: {img.size} entrada {n_in} tok", flush=True)
            streamer = TextStreamer(processor.tokenizer, skip_prompt=True, skip_special_tokens=True)
            t1 = time.time()
            with torch.inference_mode():
                saida = model.generate(**entradas, max_new_tokens=args.max_tokens, do_sample=False,
                                       streamer=streamer, eos_token_id=FINS_DE_TURNO)
            gerados = saida[0, n_in:]
            md = processor.decode(gerados, skip_special_tokens=True).split("<think>", 1)[0].strip()
            dt = time.time() - t1
            (args.saida / f"{nome}.md").write_text(md + "\n", encoding="utf-8", newline="\n")
            (args.saida / f"{nome}.json").write_text(json.dumps({
                "livro": args.livro, "pagina": pagina, "dpi": args.dpi, "imagem": list(img.size),
                "tokens_entrada": int(n_in), "tokens_saida": int(gerados.shape[0]),
                "segundos": round(dt, 1),
            }) + "\n", encoding="utf-8", newline="\n")
            print(f"{nome}: saída {gerados.shape[0]} tok, {dt:.0f}s", flush=True)
    return 0


def sem_marcacao(md: str) -> str:
    """O Markdown do modelo como o texto corrido da referência: sem marcação, tabela fila a fila."""
    t = re.sub(r"<img[^>]*>", " ", md)
    t = re.sub(r"</t[dh]>\s*", " ", t)
    t = re.sub(r"</tr>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    t = re.sub(r"^\s{0,3}#{1,6}\s*", "", t, flags=re.M)
    t = re.sub(r"^\s*[-*]\s+", "", t, flags=re.M)
    t = t.replace("**", "").replace("__", "")
    t = re.sub(r"(?<!\w)\*(\S[^*]*?)\*(?!\w)", r"\1", t)
    t = re.sub(r"\$+([^$]*)\$+", lambda m: _sem_latex(m.group(1)), t)
    # A convenção da referência: o número do lance colado ao lance (`1.♘xf7`, `25...♕xc7`)
    # e a inicial colada ao sobrenome (`J.Bolbochan`); o modelo põe espaço nos dois.
    t = re.sub(r"(?<![\w.])(\d+\.(?:\.\.)?) +(?=[♔♕♖♗♘♙♣♠♂△a-hxO])", r"\1", t)
    t = re.sub(r"\b([A-Z][a-z]?\.) +(?=[A-Z][a-z])", r"\1", t)
    for de, para in (("\\pm", "±"), ("\\mp", "∓"), ("\\infty", "∞"), ("\\rightarrow", "→"),
                     ("\\uparrow", "↑"), ("\\square", "□"), ("\\triangle", "△")):
        t = t.replace(de, para)
    return t


def _sem_latex(formula: str) -> str:
    """O lance que o modelo escreve em fórmula (`\\text{xf7} + \\text{!!}`) como texto.

    No Yusupov p. 34 ele pôs os lances das soluções em `$\\text{…}$` e deixou a
    figurina de fora; o `\\text{}` sai, e o xeque e a avaliação voltam a colar no
    lance, como na referência (`xf7+`, `g5+!!`).
    """
    t = re.sub(r"\\(?:text|underline)\{([^}]*)\}", r"\1", formula)
    # O OvisOCR3 escreve a peça como `\exists` e separa peça, captura e casa
    # (`\exists x c7`): a peça vira o mesmo coringa do OvisOCR2 (`♣`) e o lance se cola.
    t = t.replace("\\exists", "♣").replace("\\pm", "±").replace("\\mp", "∓")
    t = re.sub(r"(?<=[♣x]) +(?=[a-h]|x)", "", t)
    t = re.sub(r"\s*([+#±∓]|!!|\?\?|!\?|\?!|!|\?)(?=\s|$)", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


def com_figurinas(t: str) -> str:
    return RE_PECA.sub(lambda m: FIGURINA[m.group(1)], t)


def dobrar_pecas(t: str) -> str:
    """Toda figurina (e o ♣/△ que o modelo devolve) vira o mesmo símbolo: mede o resto.

    O símbolo é uma figurina de verdade (♘), e não o ♣: o `e_token_de_notacao`
    só reconhece o lance com figurina, e com o ♣ os lances iriam para a prosa.
    """
    return re.sub("[♔♕♖♗♘♙♚♛♜♝♞♟♣♠♂△]", "♘", t)


def medir(args: argparse.Namespace) -> int:
    from core.ocr_ab import medir_por_dominio

    variantes = ("cru", "figurinas", "peca_igual")
    soma = {v: dict.fromkeys(("c", "e", "pc", "pe", "nc", "ne"), 0) for v in variantes}
    print(f"{'página':14s} {'variante':10s} {'prosa':>7s} {'notação':>8s} {'total':>7s}   "
          f"{'produção prosa/not./total':>25s} {'s':>6s}")
    for md_path in sorted(args.saida.glob("*_p*.md")):
        nome = md_path.stem
        livro, numero = nome.split("_p")
        ref = (args.referencia / PASTAS_DE_REFERENCIA[livro] / f"p{numero}.txt").read_text(encoding="utf-8")
        meta = json.loads((args.saida / f"{nome}.json").read_text(encoding="utf-8"))
        cru = sem_marcacao(md_path.read_text(encoding="utf-8"))
        (args.saida / f"{nome}.txt").write_text(cru, encoding="utf-8", newline="\n")
        leituras = {"cru": (ref, cru), "figurinas": (ref, com_figurinas(cru)),
                    "peca_igual": (dobrar_pecas(ref), dobrar_pecas(cru))}
        for variante in variantes:
            c = medir_por_dominio(*leituras[variante])
            s = soma[variante]
            s["c"] += c["total"]["caracteres"]
            s["e"] += c["total"]["erros_de_caractere"]
            s["pc"] += c["prose"]["caracteres"]
            s["pe"] += c["prose"]["erros_de_caractere"]
            s["nc"] += c["notation"]["caracteres"]
            s["ne"] += c["notation"]["erros_de_caractere"]
            pp, pn, pt = PRODUCAO.get(nome, (0.0, 0.0, 0.0))
            print(f"{nome:14s} {variante:10s} {c['prose']['cer']:7.2%} {c['notation']['cer']:8.2%} "
                  f"{c['total']['cer']:7.2%}   {pp:7.2%} {pn:8.2%} {pt:8.2%} {meta['segundos']:6.0f}")
    for variante, s in soma.items():
        if s["c"]:
            print(f"TOTAL {variante:10s} prosa {s['pe'] / s['pc']:.2%}  notação {s['ne'] / s['nc']:.2%}  "
                  f"total {s['e'] / s['c']:.2%}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="passo", required=True)
    p_ler = sub.add_parser("ler", help="roda o modelo nas páginas e grava o Markdown")
    p_ler.add_argument("pdf", type=Path)
    p_ler.add_argument("--paginas", nargs="+", type=int, required=True, help="páginas do PDF, começando em 1")
    p_ler.add_argument("--livro", required=True, choices=sorted(PASTAS_DE_REFERENCIA))
    p_ler.add_argument("--pesos", type=Path, required=True, help="pasta do snapshot ATH-MaaS/OvisOCR2")
    p_ler.add_argument("--saida", type=Path, default=SAIDA)
    p_ler.add_argument("--dpi", type=int, default=200)
    p_ler.add_argument("--max-tokens", type=int, default=3000)
    p_ler.add_argument("--max-pixels", type=int, default=2880 * 2880)
    p_ler.add_argument("--prompt", type=Path, help="arquivo com o prompt da tarefa (o OvisOCR3 traz os "
                                                   "seus em prompts/; o de Markdown é document_markdown.txt)")
    p_medir = sub.add_parser("medir", help="compara o Markdown gravado com as referências")
    p_medir.add_argument("--saida", type=Path, default=SAIDA)
    p_medir.add_argument("--referencia", type=Path, default=REFERENCIA)
    args = parser.parse_args()
    return ler(args) if args.passo == "ler" else medir(args)


if __name__ == "__main__":
    raise SystemExit(main())
