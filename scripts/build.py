"""Build pipeline for Parábolas para Edificação.

Reads canonical JSON files from content/parabolas/, validates them against the
project schema and ADR rules, and emits:
  - data/parabolas.json
  - data/parabolas.js
  - downloads/parabolas.apkg (Anki package with deterministic IDs)

Uses Python 3 standard library only.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content" / "parabolas"
DATA_DIR = ROOT / "data"
DOWNLOADS_DIR = ROOT / "downloads"

AREAS_DA_VIDA: list[dict[str, str]] = [
    {"nome": "Porta", "slug": "porta"},
    {"nome": "Velha e Nova Maneira de Viver", "slug": "velha-e-nova-maneira"},
    {"nome": "Relacionamento entre Irmãos", "slug": "relacionamento-entre-irmaos"},
    {"nome": "Família", "slug": "familia"},
    {"nome": "Relacionamento com Deus", "slug": "relacionamento-com-deus"},
    {"nome": "Trabalho e Economia", "slug": "trabalho-e-economia"},
    {"nome": "Igreja e Missão", "slug": "igreja-e-missao"},
]

AREA_MAP = {item["nome"]: item["slug"] for item in AREAS_DA_VIDA}

VALID_FORMAS = {"narrativa", "figura"}
FORMA_LABELS = {
    "narrativa": "Narrativa (Sinóticos)",
    "figura": "Figura (João)",
}

BIBLE_URL_RE = re.compile(
    r"^https://www\.bible\.com/pt/bible/1608/(MAT|MRK|LUK|JHN)\.\d+\.ARA$"
)
HTML_TAG_RE = re.compile(r"<[^>]+>")

FIXED_TIMESTAMP = 1766700000  # 2025-12-25T22:00:00Z approx, deterministic builds
FIXED_ZIP_DATE = (2026, 12, 25, 18, 0, 0)

BASE62_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"

MODEL_ID_SITUACAO = 1710000001001
MODEL_ID_ANCORA = 1710000001002
MODEL_ID_CENA = 1710000001003


def _deterministic_int(key: str, min_val: int = 1700000000000, span: int = 299999999999) -> int:
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    raw = int.from_bytes(digest[:8], "big")
    return min_val + (raw % span)


def _deterministic_guid(key: str) -> str:
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    num = int.from_bytes(digest[:8], "big")
    chars = []
    for _ in range(10):
        num, rem = divmod(num, 62)
        chars.append(BASE62_ALPHABET[rem])
    return "".join(chars)


def _strip_html(value: str) -> str:
    return html.unescape(HTML_TAG_RE.sub("", value))


def _checksum(first_field: str) -> int:
    cleaned = _strip_html(first_field).encode("utf-8")
    return int(hashlib.sha1(cleaned).hexdigest()[:8], 16)


def _slugify_ascii(value: str) -> str:
    replacements = str.maketrans(
        "áàâãäéèêëíìîïóòôõöúùûüçÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ",
        "aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOOUUUUC",
    )
    normalized = value.translate(replacements).lower()
    normalized = re.sub(r"[^a-z0-9]+", "-", normalized).strip("-")
    return normalized


def _require_non_empty_str(obj: dict[str, Any], field: str, ctx: str) -> str:
    val = obj.get(field)
    if not isinstance(val, str) or not val.strip():
        raise ValueError(f"{ctx}: campo obrigatório '{field}' ausente ou vazio.")
    return val.strip()


def _require_str_list(obj: dict[str, Any], field: str, ctx: str, min_len: int = 1) -> list[str]:
    val = obj.get(field)
    if not isinstance(val, list) or len(val) < min_len:
        raise ValueError(f"{ctx}: campo '{field}' deve ser lista com ao menos {min_len} item(ns).")
    for idx, item in enumerate(val):
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{ctx}: item {idx} de '{field}' deve ser string não vazia.")
    return val


def load_parabolas(content_dir: Path = CONTENT_DIR) -> list[dict[str, Any]]:
    if not content_dir.exists():
        raise FileNotFoundError(f"Diretório de conteúdo não encontrado: {content_dir}")
    files = sorted(content_dir.glob("*.json"))
    if not files:
        raise ValueError(f"Nenhum arquivo JSON encontrado em {content_dir}")
    parabolas = []
    for path in files:
        with path.open("r", encoding="utf-8") as fp:
            data = json.load(fp)
        parabolas.append(data)
    parabolas.sort(key=lambda item: item.get("ordem", 0))
    return parabolas


def validate_parabolas(parabolas: list[dict[str, Any]]) -> None:
    if not parabolas:
        raise ValueError("Lista de parábolas está vazia.")

    seen_ids: set[str] = set()
    seen_orders: set[int] = set()
    seen_sit_ids: set[str] = set()
    all_ids = {p.get("id") for p in parabolas if isinstance(p.get("id"), str)}

    for idx, p in enumerate(parabolas):
        ctx = f"parabola[{idx}] ({p.get('id', 'sem-id')})"
        pid = _require_non_empty_str(p, "id", ctx)
        if pid in seen_ids:
            raise ValueError(f"{ctx}: id duplicado '{pid}'.")
        seen_ids.add(pid)

        ordem = p.get("ordem")
        if not isinstance(ordem, int) or ordem < 1:
            raise ValueError(f"{ctx}: 'ordem' deve ser inteiro >= 1.")
        if ordem in seen_orders:
            raise ValueError(f"{ctx}: ordem duplicada {ordem}.")
        seen_orders.add(ordem)

        trilha = p.get("trilha")
        if not isinstance(trilha, dict):
            raise ValueError(f"{ctx}: 'trilha' deve ser objeto.")
        _require_non_empty_str(trilha, "id", f"{ctx}.trilha")
        _require_non_empty_str(trilha, "nome", f"{ctx}.trilha")
        if not isinstance(trilha.get("ordem"), int) or trilha["ordem"] < 1:
            raise ValueError(f"{ctx}.trilha: 'ordem' deve ser inteiro >= 1.")

        _require_non_empty_str(p, "titulo", ctx)
        forma = _require_non_empty_str(p, "forma", ctx)
        if forma not in VALID_FORMAS:
            raise ValueError(f"{ctx}: 'forma' inválida '{forma}'. Use: {sorted(VALID_FORMAS)}.")

        _require_non_empty_str(p, "evangelho", ctx)
        _require_non_empty_str(p, "capitulo", ctx)
        _require_non_empty_str(p, "referenciaCompleta", ctx)

        paralelos = p.get("paralelos")
        if not isinstance(paralelos, list) or not all(isinstance(x, str) for x in paralelos):
            raise ValueError(f"{ctx}: 'paralelos' deve ser lista de strings.")

        link = _require_non_empty_str(p, "linkBiblia", ctx)
        if not BIBLE_URL_RE.match(link):
            raise ValueError(f"{ctx}: 'linkBiblia' inválido (esperado Bible.com ARA 1608): {link}")

        buscando = p.get("buscandoRevelacao")
        if not isinstance(buscando, dict):
            raise ValueError(f"{ctx}: 'buscandoRevelacao' deve ser objeto.")
        _require_non_empty_str(buscando, "instrucao", f"{ctx}.buscandoRevelacao")
        _require_str_list(buscando, "perguntas", f"{ctx}.buscandoRevelacao", min_len=1)

        _require_non_empty_str(p, "enredoEm1Minuto", ctx)

        ancora = p.get("ancora")
        if not isinstance(ancora, dict):
            raise ValueError(f"{ctx}: 'ancora' deve ser objeto.")
        _require_non_empty_str(ancora, "pergunta", f"{ctx}.ancora")
        _require_non_empty_str(ancora, "resposta", f"{ctx}.ancora")
        versiculos = ancora.get("versiculos")
        if not isinstance(versiculos, list) or not (1 <= len(versiculos) <= 2):
            raise ValueError(f"{ctx}.ancora: 'versiculos' deve conter 1 ou 2 versículos.")
        total_verse_chars = 0
        for v_idx, v in enumerate(versiculos):
            if not isinstance(v, dict):
                raise ValueError(f"{ctx}.ancora.versiculos[{v_idx}] deve ser objeto.")
            ref = _require_non_empty_str(v, "referencia", f"{ctx}.ancora.versiculos[{v_idx}]")
            if "(ARA, SBB)" not in ref:
                raise ValueError(
                    f"{ctx}.ancora.versiculos[{v_idx}]: 'referencia' deve conter '(ARA, SBB)'."
                )
            txt = _require_non_empty_str(v, "texto", f"{ctx}.ancora.versiculos[{v_idx}]")
            total_verse_chars += len(txt)
        if total_verse_chars > 450:
            raise ValueError(
                f"{ctx}.ancora: soma dos versículos ({total_verse_chars} chars) excede limite ADR 0002 (450)."
            )

        _require_non_empty_str(p, "kerigma", ctx)
        _require_non_empty_str(p, "didake", ctx)
        _require_non_empty_str(p, "cenaPista", ctx)
        _require_str_list(p, "ganchosComGraca", ctx, min_len=1)
        _require_non_empty_str(p, "cuidadoPastoral", ctx)

        situacoes = p.get("situacoesDeConversa")
        if not isinstance(situacoes, list) or len(situacoes) < 1:
            raise ValueError(f"{ctx}: 'situacoesDeConversa' deve ter ao menos 1 situação.")
        for s_idx, s in enumerate(situacoes):
            s_ctx = f"{ctx}.situacoesDeConversa[{s_idx}]"
            if not isinstance(s, dict):
                raise ValueError(f"{s_ctx}: deve ser objeto.")
            sid = _require_non_empty_str(s, "id", s_ctx)
            if sid in seen_sit_ids:
                raise ValueError(f"{s_ctx}: id de situação duplicado '{sid}'.")
            seen_sit_ids.add(sid)

            area = _require_non_empty_str(s, "areaDaVida", s_ctx)
            slug = _require_non_empty_str(s, "areaSlug", s_ctx)
            expected_slug = AREA_MAP.get(area)
            if expected_slug is None:
                raise ValueError(f"{s_ctx}: 'areaDaVida' desconhecida '{area}'.")
            if slug != expected_slug:
                raise ValueError(
                    f"{s_ctx}: 'areaSlug' '{slug}' não corresponde a '{area}' (esperado '{expected_slug}')."
                )

            _require_str_list(s, "dores", s_ctx, min_len=1)
            _require_non_empty_str(s, "falaDoIrmao", s_ctx)
            _require_non_empty_str(s, "porqueIlumina", s_ctx)
            _require_non_empty_str(s, "ganchoComGraca", s_ctx)

            rel = s.get("parabolasRelacionadas", [])
            if not isinstance(rel, list):
                raise ValueError(f"{s_ctx}: 'parabolasRelacionadas' deve ser lista.")
            for rel_id in rel:
                if rel_id == pid:
                    raise ValueError(f"{s_ctx}: parábola não pode referenciar a si mesma ('{rel_id}').")
                if rel_id not in all_ids:
                    raise ValueError(
                        f"{s_ctx}: parábola relacionada '{rel_id}' não encontrada na base."
                    )


def build_web_bundle(parabolas: list[dict[str, Any]]) -> dict[str, Any]:
    trilhas_map: dict[str, dict[str, Any]] = {}
    for p in parabolas:
        t = p["trilha"]
        if t["id"] not in trilhas_map:
            trilhas_map[t["id"]] = {
                "id": t["id"],
                "ordem": t["ordem"],
                "nome": t["nome"],
                "quantidadeParabolas": 0,
            }
        trilhas_map[t["id"]]["quantidadeParabolas"] += 1

    trilhas = sorted(trilhas_map.values(), key=lambda item: item["ordem"])
    return {
        "generatedFrom": "content/parabolas",
        "areasDaVida": AREAS_DA_VIDA,
        "trilhas": trilhas,
        "parabolas": parabolas,
    }


def _anki_css() -> str:
    return """
.card {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  font-size: 16px;
  line-height: 1.55;
  text-align: left;
  color: #1e2421;
  background-color: #fbf9f5;
  max-width: 640px;
  margin: 0 auto;
  padding: 20px 18px;
}

.nightMode .card,
.night_mode .card {
  color: #ece8e0;
  background-color: #161918;
}

.badge {
  display: inline-block;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.03em;
  text-transform: uppercase;
  padding: 4px 10px;
  border-radius: 999px;
  background: #e6f0ec;
  color: #2c5e4f;
  margin-bottom: 14px;
}

.nightMode .badge,
.night_mode .badge {
  background: #22352f;
  color: #8fd0ba;
}

.titulo {
  font-family: Georgia, "Times New Roman", serif;
  font-size: 24px;
  font-weight: 700;
  margin: 4px 0;
  color: #1e2421;
}

.nightMode .titulo,
.night_mode .titulo {
  color: #f4f0e8;
}

.ref {
  font-size: 14px;
  color: #54605a;
  margin-bottom: 14px;
}

.nightMode .ref,
.night_mode .ref {
  color: #a8b2ad;
}

.capitulo-destaque {
  font-family: Georgia, "Times New Roman", serif;
  font-size: 28px;
  font-weight: 700;
  color: #2c5e4f;
  margin: 6px 0 4px;
}

.nightMode .capitulo-destaque,
.night_mode .capitulo-destaque {
  color: #8fd0ba;
}

.fala {
  font-family: Georgia, "Times New Roman", serif;
  font-size: 19px;
  line-height: 1.5;
  background: #ffffff;
  border-left: 4px solid #2c5e4f;
  padding: 14px 16px;
  border-radius: 8px;
  margin: 8px 0 16px;
}

.nightMode .fala,
.night_mode .fala {
  background: #202523;
  border-left-color: #8fd0ba;
}

.prompt {
  font-size: 14px;
  font-style: italic;
  color: #54605a;
  margin-top: 10px;
}

.nightMode .prompt,
.night_mode .prompt {
  color: #a8b2ad;
}

.bloco {
  background: #ffffff;
  border: 1px solid #e3dcd1;
  border-radius: 10px;
  padding: 12px 14px;
  margin: 12px 0;
}

.nightMode .bloco,
.night_mode .bloco {
  background: #202523;
  border-color: #343d39;
}

.label {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: #2c5e4f;
  margin-bottom: 4px;
}

.nightMode .label,
.night_mode .label {
  color: #8fd0ba;
}

.cuidado {
  background: #fdf5e8;
  border: 1px solid #d99b43;
  color: #5d370a;
  border-radius: 10px;
  padding: 12px 14px;
  margin: 12px 0;
  font-size: 14px;
}

.nightMode .cuidado,
.night_mode .cuidado {
  background: #2b2316;
  border-color: #c28e3c;
  color: #f3d29b;
}

.verso {
  font-style: italic;
  font-size: 14px;
  color: #3d4843;
  margin-top: 8px;
}

.nightMode .verso,
.night_mode .verso {
  color: #c7cfc9;
}

.relacionadas {
  font-size: 13px;
  color: #54605a;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed #d5cdc0;
}

.nightMode .relacionadas,
.night_mode .relacionadas {
  color: #a8b2ad;
  border-top-color: #3a4440;
}

hr#answer {
  border: none;
  border-top: 1px solid #e3dcd1;
  margin: 18px 0;
}

.nightMode hr#answer,
.night_mode hr#answer {
  border-top-color: #343d39;
}
""".strip()


def _make_fields(names: list[str]) -> list[dict[str, Any]]:
    return [
        {
            "name": name,
            "ord": idx,
            "sticky": False,
            "rtl": False,
            "font": "Arial",
            "size": 16,
            "media": [],
        }
        for idx, name in enumerate(names)
    ]


def _make_model(
    model_id: int,
    name: str,
    deck_id: int,
    field_names: list[str],
    qfmt: str,
    afmt: str,
    sortf: int = 0,
) -> dict[str, Any]:
    return {
        "id": str(model_id),
        "name": name,
        "type": 0,
        "mod": FIXED_TIMESTAMP,
        "usn": 0,
        "sortf": sortf,
        "did": deck_id,
        "tmpls": [
            {
                "name": "Cartão 1",
                "ord": 0,
                "qfmt": qfmt,
                "afmt": afmt,
                "bqfmt": "",
                "bafmt": "",
                "did": None,
                "bfont": "",
                "bsize": 0,
            }
        ],
        "flds": _make_fields(field_names),
        "css": _anki_css(),
        "latexPre": (
            "\\documentclass[12pt]{article}\n"
            "\\special{papersize=3in,5in}\n"
            "\\usepackage[utf8]{inputenc}\n"
            "\\usepackage{amssymb,amsmath}\n"
            "\\pagestyle{empty}\n"
            "\\setlength{\\parindent}{0in}\n"
            "\\begin{document}\n"
        ),
        "latexPost": "\\end{document}",
        "latexsvg": False,
        "req": [[0, "any", [0]]],
        "tags": [],
        "vers": [],
    }


def _format_versiculos_html(versiculos: list[dict[str, str]]) -> str:
    parts = []
    for v in versiculos:
        txt = html.escape(v["texto"])
        ref = html.escape(v["referencia"])
        parts.append(f"&ldquo;{txt}&rdquo; <br><strong>{ref}</strong>")
    return "<br><br>".join(parts)


def _create_anki_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE col (
            id              integer primary key,
            crt             integer not null,
            mod             integer not null,
            scm             integer not null,
            ver             integer not null,
            dty             integer not null,
            usn             integer not null,
            ls              integer not null,
            conf            text not null,
            models          text not null,
            decks           text not null,
            dconf           text not null,
            tags            text not null
        );
        CREATE TABLE notes (
            id              integer primary key,
            guid            text not null,
            mid             integer not null,
            mod             integer not null,
            usn             integer not null,
            tags            text not null,
            flds            text not null,
            sfld            integer not null,
            csum            integer not null,
            flags           integer not null,
            data            text not null
        );
        CREATE TABLE cards (
            id              integer primary key,
            nid             integer not null,
            did             integer not null,
            ord             integer not null,
            mod             integer not null,
            usn             integer not null,
            type            integer not null,
            queue           integer not null,
            due             integer not null,
            ivl             integer not null,
            factor          integer not null,
            reps            integer not null,
            lapses          integer not null,
            left            integer not null,
            odue            integer not null,
            odid            integer not null,
            flags           integer not null,
            data            text not null
        );
        CREATE TABLE revlog (
            id              integer primary key,
            cid             integer not null,
            usn             integer not null,
            ease            integer not null,
            ivl             integer not null,
            lastIvl         integer not null,
            factor          integer not null,
            time            integer not null,
            type            integer not null
        );
        CREATE TABLE graves (
            usn             integer not null,
            oid             integer not null,
            type            integer not null
        );
        CREATE INDEX ix_notes_usn on notes (usn);
        CREATE INDEX ix_cards_usn on cards (usn);
        CREATE INDEX ix_revlog_usn on revlog (usn);
        CREATE INDEX ix_cards_nid on cards (nid);
        CREATE INDEX ix_cards_sched on cards (did, queue, due);
        CREATE INDEX ix_revlog_cid on revlog (cid);
        CREATE INDEX ix_notes_csum on notes (csum);
        """
    )


def _deck_entry(deck_id: int, name: str) -> dict[str, Any]:
    return {
        "id": deck_id,
        "name": name,
        "mod": FIXED_TIMESTAMP,
        "usn": 0,
        "lrnToday": [0, 0],
        "revToday": [0, 0],
        "newToday": [0, 0],
        "timeToday": [0, 0],
        "collapsed": False,
        "browserCollapsed": False,
        "desc": "",
        "dyn": 0,
        "conf": 1,
        "extendNew": 0,
        "extendRev": 0,
    }


def _subdeck_name_for_trilha(trilha: dict[str, Any]) -> str:
    ordem = f"{trilha['ordem']:02d}"
    if trilha["id"] == "trilha-01-essenciais":
        return f"Parábolas::{ordem} - Trilha Inicial"
    return f"Parábolas::{ordem} - {trilha['nome']}"


def generate_apkg(parabolas: list[dict[str, Any]], output_path: Path) -> dict[str, int]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    title_by_id = {p["id"]: f"{p['titulo']} ({p['capitulo']})" for p in parabolas}

    parent_deck_id = _deterministic_int("deck:Parábolas")
    decks: dict[str, dict[str, Any]] = {
        "1": _deck_entry(1, "Default"),
        str(parent_deck_id): _deck_entry(parent_deck_id, "Parábolas"),
    }
    trilha_deck_ids: dict[str, int] = {}
    for p in parabolas:
        trilha = p["trilha"]
        tid = trilha["id"]
        if tid not in trilha_deck_ids:
            dname = _subdeck_name_for_trilha(trilha)
            did = _deterministic_int(f"deck:{tid}")
            trilha_deck_ids[tid] = did
            decks[str(did)] = _deck_entry(did, dname)

    default_did = next(iter(trilha_deck_ids.values()))

    model_situacao = _make_model(
        MODEL_ID_SITUACAO,
        "Parábolas — Situação de Conversa",
        default_did,
        [
            "Chave",
            "AreaDaVida",
            "FalaDoIrmao",
            "ParabolaTitulo",
            "Capitulo",
            "ReferenciaCompleta",
            "PorqueIlumina",
            "AncoraPergunta",
            "AncoraResposta",
            "VersiculoAncora",
            "GanchoComGraca",
            "CuidadoPastoral",
            "ParabolasRelacionadas",
        ],
        qfmt=(
            '<div class="badge">Situação de Conversa · {{AreaDaVida}}</div>'
            '<div class="fala">&ldquo;{{FalaDoIrmao}}&rdquo;</div>'
            '<div class="prompt">Qual parábola ilumina esta conversa — e como você a traria com graça?</div>'
        ),
        afmt=(
            '{{FrontSide}}<hr id="answer">'
            '<div class="titulo">{{ParabolaTitulo}}</div>'
            '<div class="ref">{{Capitulo}} &middot; {{ReferenciaCompleta}}</div>'
            '<div class="bloco"><div class="label">Por que ilumina</div>{{PorqueIlumina}}</div>'
            '<div class="bloco">'
            '<div class="label">Âncora (Catequese)</div>'
            '<strong>{{AncoraPergunta}}</strong><br>{{AncoraResposta}}'
            '<div class="verso">{{VersiculoAncora}}</div>'
            '</div>'
            '<div class="bloco"><div class="label">Gancho com Graça</div>{{GanchoComGraca}}</div>'
            '<div class="cuidado"><strong>Cuidado Pastoral:</strong> {{CuidadoPastoral}}</div>'
            '{{#ParabolasRelacionadas}}'
            '<div class="relacionadas"><strong>Também ilumina este tema:</strong> {{ParabolasRelacionadas}}</div>'
            '{{/ParabolasRelacionadas}}'
        ),
    )

    model_ancora = _make_model(
        MODEL_ID_ANCORA,
        "Parábolas — Âncora (Kerigma & Didaké)",
        default_did,
        [
            "Chave",
            "Forma",
            "ParabolaTitulo",
            "Capitulo",
            "ReferenciaCompleta",
            "AncoraPergunta",
            "AncoraResposta",
            "VersiculoAncora",
            "Kerigma",
            "Didake",
            "Enredo",
        ],
        qfmt=(
            '<div class="badge">Âncora · {{Forma}}</div>'
            '<div class="titulo">{{ParabolaTitulo}}</div>'
            '<div class="ref">{{Capitulo}}</div>'
            '<div class="prompt">Qual é a frase-âncora, o Kerigma (fé) e a Didaké (obediência)?</div>'
        ),
        afmt=(
            '{{FrontSide}}<hr id="answer">'
            '<div class="bloco">'
            '<div class="label">Âncora (Catequese)</div>'
            '<strong>{{AncoraPergunta}}</strong><br>{{AncoraResposta}}'
            '<div class="verso">{{VersiculoAncora}}</div>'
            '</div>'
            '<div class="bloco"><div class="label">Kerigma (Verdade que gera fé)</div>{{Kerigma}}</div>'
            '<div class="bloco"><div class="label">Didaké (Chamado prático)</div>{{Didake}}</div>'
            '<div class="bloco"><div class="label">Enredo em 1 Minuto</div>{{Enredo}}</div>'
            '<div class="ref">Referência completa: {{ReferenciaCompleta}}</div>'
        ),
    )

    model_cena = _make_model(
        MODEL_ID_CENA,
        "Parábolas — Cena e Capítulo",
        default_did,
        [
            "Chave",
            "Forma",
            "CenaPista",
            "ParabolaTitulo",
            "Capitulo",
            "ReferenciaCompleta",
            "AncoraResposta",
        ],
        qfmt=(
            '<div class="badge">Cena → Nome e Capítulo</div>'
            '<div class="fala">{{CenaPista}}</div>'
            '<div class="prompt">Qual é essa parábola e em qual livro e capítulo ela está?</div>'
        ),
        afmt=(
            '{{FrontSide}}<hr id="answer">'
            '<div class="titulo">{{ParabolaTitulo}}</div>'
            '<div class="capitulo-destaque">{{Capitulo}}</div>'
            '<div class="ref">Consulta: {{ReferenciaCompleta}} &middot; {{Forma}}</div>'
            '<div class="bloco"><div class="label">Ideia central</div>{{AncoraResposta}}</div>'
        ),
    )

    models = {
        str(MODEL_ID_SITUACAO): model_situacao,
        str(MODEL_ID_ANCORA): model_ancora,
        str(MODEL_ID_CENA): model_cena,
    }

    conf = {
        "nextPos": 1,
        "estTimes": True,
        "activeDecks": [1],
        "sortType": "noteFld",
        "timeLim": 0,
        "sortBackwards": False,
        "addToCur": True,
        "curDeck": default_did,
        "newBury": True,
        "newSpread": 0,
        "dueCounts": True,
        "curModel": str(MODEL_ID_SITUACAO),
        "collapseTime": 1200,
    }

    dconf = {
        "1": {
            "id": 1,
            "mod": FIXED_TIMESTAMP,
            "name": "Default",
            "usn": 0,
            "maxTaken": 60,
            "autoplay": True,
            "timer": 0,
            "replayq": True,
            "new": {
                "bury": True,
                "delays": [1, 10],
                "initialFactor": 2500,
                "ints": [1, 4, 7],
                "order": 1,
                "perDay": 20,
            },
            "lapse": {
                "delays": [10],
                "leechAction": 0,
                "leechFails": 8,
                "minInt": 1,
                "mult": 0.0,
            },
            "rev": {
                "bury": True,
                "ease4": 1.3,
                "fuzz": 0.05,
                "ivlFct": 1.0,
                "maxIvl": 36500,
                "perDay": 200,
            },
        }
    }

    used_nids: set[int] = set()
    used_cids: set[int] = set()
    used_guids: set[str] = set()
    notes_rows: list[tuple[Any, ...]] = []
    cards_rows: list[tuple[Any, ...]] = []

    counts = {"situacao": 0, "ancora": 0, "cena": 0}
    due_counter = 1

    def add_note_and_card(
        canonical_key: str,
        model_id: int,
        deck_id: int,
        tags: list[str],
        fields: list[str],
    ) -> None:
        nonlocal due_counter
        nid = _deterministic_int(f"nid:{canonical_key}")
        cid = _deterministic_int(f"cid:{canonical_key}")
        guid = _deterministic_guid(canonical_key)

        if nid in used_nids or cid in used_cids or guid in used_guids:
            raise RuntimeError(f"Colisão de identificador determinístico para '{canonical_key}'.")
        used_nids.add(nid)
        used_cids.add(cid)
        used_guids.add(guid)

        flds_str = "\x1f".join(fields)
        sfld = _strip_html(fields[0])
        csum = _checksum(fields[0])
        padded_tags = " " + " ".join(sorted(set(tags))) + " "

        notes_rows.append(
            (
                nid,
                guid,
                model_id,
                FIXED_TIMESTAMP,
                0,
                padded_tags,
                flds_str,
                sfld,
                csum,
                0,
                "",
            )
        )
        cards_rows.append(
            (
                cid,
                nid,
                deck_id,
                0,
                FIXED_TIMESTAMP,
                0,
                0,  # type: new
                0,  # queue: new
                due_counter,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                "",
            )
        )
        due_counter += 1

    for p in parabolas:
        tid = p["trilha"]["id"]
        deck_id = trilha_deck_ids[tid]
        forma_label = FORMA_LABELS[p["forma"]]
        evang_slug = _slugify_ascii(p["evangelho"])
        versos_html = _format_versiculos_html(p["ancora"]["versiculos"])
        base_tags = [
            f"trilha::{tid}",
            f"forma::{p['forma']}",
            f"evangelho::{evang_slug}",
        ]

        # Tipo 1 — Situação de Conversa
        for s_idx, sit in enumerate(p["situacoesDeConversa"], start=1):
            rel_labels = [
                title_by_id[rid] for rid in sit.get("parabolasRelacionadas", []) if rid in title_by_id
            ]
            rel_html = html.escape(" · ".join(rel_labels))
            chave = html.escape(f"{p['titulo']} ({p['capitulo']}) — Situação {s_idx}")
            add_note_and_card(
                canonical_key=f"parabolas:v1:situacao:{sit['id']}",
                model_id=MODEL_ID_SITUACAO,
                deck_id=deck_id,
                tags=base_tags + ["tipo::situacao", f"area::{sit['areaSlug']}"],
                fields=[
                    chave,
                    html.escape(sit["areaDaVida"]),
                    html.escape(sit["falaDoIrmao"]),
                    html.escape(p["titulo"]),
                    html.escape(p["capitulo"]),
                    html.escape(p["referenciaCompleta"]),
                    html.escape(sit["porqueIlumina"]),
                    html.escape(p["ancora"]["pergunta"]),
                    html.escape(p["ancora"]["resposta"]),
                    versos_html,
                    html.escape(sit["ganchoComGraca"]),
                    html.escape(p["cuidadoPastoral"]),
                    rel_html,
                ],
            )
            counts["situacao"] += 1

        # Tipo 2 — Âncora (Kerigma & Didaké)
        area_tags = [f"area::{s['areaSlug']}" for s in p["situacoesDeConversa"]]
        chave_ancora = html.escape(f"{p['titulo']} ({p['capitulo']}) — Âncora")
        add_note_and_card(
            canonical_key=f"parabolas:v1:ancora:{p['id']}",
            model_id=MODEL_ID_ANCORA,
            deck_id=deck_id,
            tags=base_tags + ["tipo::ancora"] + area_tags,
            fields=[
                chave_ancora,
                html.escape(forma_label),
                html.escape(p["titulo"]),
                html.escape(p["capitulo"]),
                html.escape(p["referenciaCompleta"]),
                html.escape(p["ancora"]["pergunta"]),
                html.escape(p["ancora"]["resposta"]),
                versos_html,
                html.escape(p["kerigma"]),
                html.escape(p["didake"]),
                html.escape(p["enredoEm1Minuto"]),
            ],
        )
        counts["ancora"] += 1

        # Tipo 3 — Cena e Capítulo
        chave_cena = html.escape(f"{p['titulo']} ({p['capitulo']}) — Cena")
        add_note_and_card(
            canonical_key=f"parabolas:v1:cena:{p['id']}",
            model_id=MODEL_ID_CENA,
            deck_id=deck_id,
            tags=base_tags + ["tipo::cena"] + area_tags,
            fields=[
                chave_cena,
                html.escape(forma_label),
                html.escape(p["cenaPista"]),
                html.escape(p["titulo"]),
                html.escape(p["capitulo"]),
                html.escape(p["referenciaCompleta"]),
                html.escape(p["ancora"]["resposta"]),
            ],
        )
        counts["cena"] += 1

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "collection.anki2"
        conn = sqlite3.connect(db_path)
        try:
            _create_anki_schema(conn)
            conn.execute(
                """
                INSERT INTO col VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    1,
                    FIXED_TIMESTAMP,
                    FIXED_TIMESTAMP * 1000,
                    FIXED_TIMESTAMP * 1000,
                    11,
                    0,
                    0,
                    0,
                    json.dumps(conf, ensure_ascii=False),
                    json.dumps(models, ensure_ascii=False),
                    json.dumps(decks, ensure_ascii=False),
                    json.dumps(dconf, ensure_ascii=False),
                    "{}",
                ),
            )
            conn.executemany(
                "INSERT INTO notes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                notes_rows,
            )
            conn.executemany(
                "INSERT INTO cards VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                cards_rows,
            )
            conn.commit()
        finally:
            conn.close()

        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            info_db = zipfile.ZipInfo("collection.anki2", date_time=FIXED_ZIP_DATE)
            info_db.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info_db, db_path.read_bytes())

            info_media = zipfile.ZipInfo("media", date_time=FIXED_ZIP_DATE)
            info_media.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info_media, b"{}")

    return counts


def build_all(
    content_dir: Path = CONTENT_DIR,
    data_dir: Path = DATA_DIR,
    downloads_dir: Path = DOWNLOADS_DIR,
) -> dict[str, Any]:
    parabolas = load_parabolas(content_dir)
    validate_parabolas(parabolas)

    data_dir.mkdir(parents=True, exist_ok=True)
    bundle = build_web_bundle(parabolas)
    json_text = json.dumps(bundle, ensure_ascii=False, indent=2) + "\n"

    json_path = data_dir / "parabolas.json"
    js_path = data_dir / "parabolas.js"
    json_path.write_text(json_text, encoding="utf-8")
    js_path.write_text(f"window.PARABOLAS_DATA = {json_text.rstrip()};\n", encoding="utf-8")

    apkg_path = downloads_dir / "parabolas.apkg"
    card_counts = generate_apkg(parabolas, apkg_path)

    total_situacoes = sum(len(p["situacoesDeConversa"]) for p in parabolas)
    total_cards = sum(card_counts.values())
    return {
        "parabolas": len(parabolas),
        "situacoes": total_situacoes,
        "cards": total_cards,
        "card_counts": card_counts,
        "json_path": json_path,
        "js_path": js_path,
        "apkg_path": apkg_path,
    }


def main() -> int:
    summary = build_all()
    cc = summary["card_counts"]
    print(
        f"Build concluído: {summary['parabolas']} parábolas, "
        f"{summary['situacoes']} situações de conversa, "
        f"{summary['cards']} cartões Anki "
        f"(situação={cc['situacao']}, âncora={cc['ancora']}, cena={cc['cena']})."
    )
    print(f"  - {summary['json_path']}")
    print(f"  - {summary['js_path']}")
    print(f"  - {summary['apkg_path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
