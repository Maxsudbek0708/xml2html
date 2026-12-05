#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
xml2test.py — MyTestX (.xml) faylini interaktiv oflayn test (.html) ga aylantiradi.

Natija: bitta HTML fayl (internet kerak emas). Ichida 3 rejim bor:
Mashq, Imtihon, Yodlash; savollar va variantlar aralashtiriladi; natijalar
brauzerda saqlanadi; tungi rejim; savollar xaritasi; xatolar tahlili.

Ishlatish:
    python xml2test.py                       # oyna ochiladi, XML(lar)ni tanlaysiz
    python xml2test.py BKFB.xml              # bevosita
    python xml2test.py BKFB.xml -t "Boʻlinmalar kundalik faoliyatini boshqarish"
    python xml2test.py *.xml --keep-all      # variantlarni tozalamasdan

Faqat standart kutubxona ishlatiladi — hech narsa oʻrnatish shart emas.
"""
import argparse
import hashlib
import html
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path
import xml.etree.ElementTree as ET

# --------------------------------------------------------------------------
# Matnni tozalash
# --------------------------------------------------------------------------

# Bu soʻzlardagi imlo xatolari avtomatik tuzatiladi (kichik/katta harf saqlanadi;
# toʻgʻrisi bosh harf bilan boshlansa — oʻshanday yoziladi). Oʻzingiznikini qoʻshing:
#     (xato_qism_regexi, toʻgʻrisi)
TYPO_FIXES = [
    (r"\bo[ʻ’]?zbekiston", "Oʻzbekiston"),
    (r"\bxuquq", "huquq"),
    (r"\bxujjat", "hujjat"),
    (r"\bxisob", "hisob"),
    (r"\bxudud", "hudud"),
    (r"\bshaxar", "shahar"),
    (r"\bobekt", "obyekt"),
    (r"\bshrifit", "shrift"),
    (r"\btinlovchi", "tinglovchi"),
    (r"\bnechchi\b", "necha"),
    (r"\betkaz", "yetkaz"),
    (r"\bechish\b", "yechish"),
    (r"\bbolinma", "boʻlinma"),
    (r"\bboʻlimdd", "boʻlimd"),
    (r"\bmeyor", "me’yor"),
    (r"\bmalumot", "ma’lumot"),
    (r"\bguguh", "guruh"),
    (r"\bya’niy\b", "ya’ni"),
    (r"\byunaltir", "yoʻnaltir"),
    (r"\bustum", "ustun"),
    (r"(?<=[\w)])laming\b", "larning"),
    (r"\?\?\?(.+?)\?\?\?", "“\\1”"),
    (r"\btauuorgar", "tayyorgar"),
    (r"\bNev Roman\b", "New Roman"),
    (r"(?<=\d)yil\b", " yil"),
]

APOS = "'`´‘’ʻʼ"
_RE_APOS = re.compile(r"(\w)[" + APOS + r"](?=\w)")


def fix_apostrophes(s: str) -> str:
    """o', g' -> oʻ, gʻ (U+02BB);  boshqa joyda -> ’ (U+2019, tutuq belgisi)."""
    return _RE_APOS.sub(lambda m: m[1] + ("ʻ" if m[1] in "oOgG" else "’"), s)


def fix_typos(s: str) -> str:
    for pat, new in TYPO_FIXES:
        def rep(m, new=new):
            r = m.expand(new)
            if m[0] == r:
                return r
            if r[:1].isupper():                  # bosh harfli (xos ism) — aynan shunday
                return r
            return r[:1].upper() + r[1:] if m[0][:1].isupper() else r
        s = re.sub(pat, rep, s, flags=re.I)
    return s


def clean_text(s: str, *, fix: bool = True) -> str:
    s = re.sub(r"\s+", " ", (s or "").replace("\u00a0", " ")).strip()
    s = fix_apostrophes(s)
    if fix:
        s = fix_typos(s)
    s = re.sub(r"\s+([,.;:?!])", r"\1", s)          # tinish belgisi oldidagi boʻshliq
    s = re.sub(r",(?=[^\W\d_])", ", ", s)            # vergul(dan) keyin boʻshliq
    s = s[:1].upper() + s[1:]                        # bosh harf bilan boshlansin
    if s and s[-1] not in ".?!…":                    # oxirida nuqta boʻlsin
        s = s.rstrip(";:,") + "."
    return s


# --------------------------------------------------------------------------
# Notoʻgʻri ("begona") variantlarni aniqlash
# --------------------------------------------------------------------------
# MyTestX importi baʼzan har bir savolga boshqa savollardan nusxa olingan
# qoʻshimcha variant qoʻshib yuboradi. Bunday variant: (1) boshqa savolning
# varianti bilan deyarli bir xil va (2) oʻz savoliga mazmunan bogʻlanmagan.

def _tokens(s: str) -> set:
    return set(re.findall(r"\w+", s.lower().replace("ʻ", "").replace("’", "")))


def _jacc(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def drop_foreign_variants(items):
    """items: [{'q', 'o': [str, ...]}], o[0] — toʻgʻri javob.

    Faqat OXIRGI variant tekshiriladi (import xatosi doim oxiriga qoʻshadi).
    U quyidagi hollarda begona hisoblanib olib tashlanadi:
      * oʻz savolining boshqa variantlariga oʻxshamaydi VA boshqa savolda deyarli
        aynan bor (nusxa), yoki
      * hech bir savolga oʻxshamaydi va oʻz savoliga ham mutlaqo bogʻlanmagan.
    """
    toks = [[_tokens(o) for o in it["o"]] for it in items]
    report = []
    for i, it in enumerate(items):
        if len(it["o"]) < 4:
            continue
        k = len(it["o"]) - 1
        tk = toks[i][k]
        own = max(_jacc(tk, t) for j, t in enumerate(toks[i]) if j != k)
        dup = max((_jacc(tk, t) for j, ts in enumerate(toks) if j != i for t in ts), default=0.0)
        if (own < 0.25 and dup >= 0.75) or (own < 0.15 and dup < 0.5):
            report.append((i + 1, it["o"].pop()))
    return items, report


# --------------------------------------------------------------------------
# XML oʻqish
# --------------------------------------------------------------------------

def _plain(el, path):
    if el is None:
        return ""
    t = el.findtext(path + "/PlainText") or el.findtext(path + "/PlainText2") or ""
    if not t:  # zaxira: RTF dan matn olish
        rtf = el.findtext(path + "/RTF") or ""
        t = re.sub(r"\\par\b|\\[a-z]+-?\d* ?|[{}]", " ", rtf)
    return t


def read_xml(path: Path, *, fix=True):
    root = ET.parse(path).getroot()
    title = (root.findtext(".//TestOptions/Title") or path.stem).strip()
    items, warns, seen = [], [], set()
    for n, task in enumerate(root.iter("Task"), 1):
        q = clean_text(_plain(task, "QuestionText"), fix=fix)
        if not q:
            warns.append(f"{n}-vazifa: savol matni yoʻq — oʻtkazib yuborildi")
            continue
        right, wrong = [], []
        for v in task.findall("./Variants/VariantText"):
            t = clean_text(_plain(v, "."), fix=fix)
            if not t or t == ".":
                continue
            (right if v.get("CorrectAnswer") == "True" else wrong).append(t)
        if not right:
            warns.append(f"{n}-vazifa ({q[:40]}…): toʻgʻri javob belgilanmagan — oʻtkazib yuborildi")
            continue
        if len(right) > 1:
            warns.append(f"{n}-vazifa: bir nechta toʻgʻri javob bor, faqat birinchisi olindi")
        opts = []
        for t in right[:1] + wrong:              # toʻgʻri javob doim birinchi
            if t not in opts:                    # aynan bir xil variantlarni olib tashlash
                opts.append(t)
        if len(opts) < 2:
            warns.append(f"{n}-vazifa: variantlar yetarli emas — oʻtkazib yuborildi")
            continue
        key = (q.lower(), tuple(opts))
        if key in seen:
            warns.append(f"{n}-vazifa: aynan takrorlangan savol — oʻtkazib yuborildi")
            continue
        seen.add(key)
        items.append({"q": q, "o": opts[:4]})
    return title, items, warns


# --------------------------------------------------------------------------
# HTML yasash
# --------------------------------------------------------------------------

def guess_title(xml_title: str) -> str:
    t = re.sub(r"\.(txt|xml|docx?)$", "", xml_title.strip(), flags=re.I)
    return t.strip() or "Test"


def guess_mark(title: str) -> str:
    first = re.split(r"[\s_\-]+", title.strip())[0] if title.strip() else "TEST"
    return (first.upper() if first.isascii() and len(first) <= 6 else "TEST")[:6]


def build_html(title: str, mark: str, items: list) -> str:
    data = [{"id": i, "q": it["q"], "o": it["o"]} for i, it in enumerate(items, 1)]
    payload = json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")
    sig = hashlib.sha1(payload.encode("utf-8")).hexdigest()[:10]
    slug = re.sub(r"[^a-z0-9]+", "-", mark.lower()).strip("-") or "test"
    out = TEMPLATE
    for k, v in {
        "@@TITLE_HTML@@": html.escape(title),
        "@@MARK_HTML@@": html.escape(mark),
        "@@TITLE_JSON@@": json.dumps(title, ensure_ascii=False).replace("</", "<\\/"),
        "@@KEY@@": f"{slug}-test-v2",
        "@@SIG@@": sig,
        "@@QUESTIONS@@": payload,
    }.items():
        out = out.replace(k, v)
    return out


def convert(xml_path: Path, *, title=None, mark=None, out=None, fix=True, clean=True):
    xml_title, items, warns = read_xml(xml_path, fix=fix)
    dropped = []
    if clean:
        items, dropped = drop_foreign_variants(items)
    if not items:
        raise SystemExit(f"{xml_path.name}: savol topilmadi")
    title = fix_apostrophes(re.sub(r"\s+", " ", title).strip()) if title else guess_title(xml_title)
    mark = (mark or guess_mark(title)).strip()
    out = Path(out) if out else xml_path.with_name(xml_path.stem + "_test.html")
    out.write_text(build_html(title, mark, items), encoding="utf-8", newline="\n")
    return out, items, warns, dropped


# --------------------------------------------------------------------------
# Buyruq qatori / oyna
# --------------------------------------------------------------------------

def pick_files():
    try:
        import tkinter as tk
        from tkinter import filedialog
        tk.Tk().withdraw()
        return list(filedialog.askopenfilenames(
            title="XML fayl(lar)ni tanlang",
            filetypes=[("XML fayllar", "*.xml"), ("Barcha fayllar", "*.*")]))
    except Exception:
        return []


def ask_title(default: str):
    try:
        import tkinter as tk
        from tkinter import simpledialog
        r = tk.Tk(); r.withdraw()
        v = simpledialog.askstring("Test nomi", "Test (fan) nomi — sahifa sarlavhasida chiqadi:",
                                   initialvalue=default, parent=r)
        r.destroy()
        return v.strip() if v and v.strip() else default
    except Exception:
        return default


def main(argv=None):
    ap = argparse.ArgumentParser(description="MyTestX XML -> interaktiv HTML test")
    ap.add_argument("files", nargs="*", help="XML fayl(lar); bermasangiz oyna ochiladi")
    ap.add_argument("-t", "--title", help="fan/test nomi (standart: XML ichidagi nom)")
    ap.add_argument("-m", "--mark", help="yuqori chapdagi qisqa belgi (standart: nomning 1-soʻzi)")
    ap.add_argument("-o", "--out", help="chiqish fayli (faqat bitta XML uchun)")
    ap.add_argument("--keep-all", action="store_true", help="begona variantlarni tozalamaslik")
    ap.add_argument("--no-fix", action="store_true", help="imlo tuzatishlarini oʻchirish")
    a = ap.parse_args(argv)

    files = a.files or pick_files()
    if not files:
        print("Fayl tanlanmadi!")
        return 1
    if a.out and len(files) > 1:
        ap.error("--out faqat bitta XML bilan ishlaydi")

    interactive = not a.files and not a.title
    for f in files:
        p = Path(f)
        title = a.title
        if interactive:                           # oyna rejimida nomini soʻraymiz
            try:
                title = ask_title(guess_title(ET.parse(p).getroot().findtext(".//TestOptions/Title") or p.stem))
            except ET.ParseError:
                pass
        out, items, warns, dropped = convert(
            p, title=title, mark=a.mark, out=a.out,
            fix=not a.no_fix, clean=not a.keep_all)
        print(f"Tayyor: {len(items)} ta savol -> {out}")
        for w in warns:
            print("  ! " + w)
        if dropped:
            print(f"  {len(dropped)} ta begona variant olib tashlandi (tekshirib chiqing; "
                  f"kerak boʻlmasa --keep-all):")
            for qn, o in dropped:
                print(f"    {qn}-savol: {o[:70]}{'…' if len(o) > 70 else ''}")
    return 0


# --------------------------------------------------------------------------
# HTML shablon (test ilovasi). Oʻzgartirmoqchi boʻlsangiz — shu yerni tahrirlang.
# @@...@@ belgilari avtomatik toʻldiriladi.
# --------------------------------------------------------------------------
TEMPLATE = r'''<!DOCTYPE html>
<html lang="uz">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>@@TITLE_HTML@@ — test</title>
<style>
:root{
  --paper:#eceee4; --card:#f8f9f3; --ink:#1d2218; --muted:#586050; --line:#cdd2bd;
  --accent:#3f4f2c; --accent-2:#2e3b20; --on-accent:#fff; --tint:#e3e9d3;
  --brass:#8f6613; --ok:#276335; --ok-bg:#dcebd9; --bad:#9c3427; --bad-bg:#f5dfda;
  --shadow:0 1px 0 rgba(29,34,24,.05), 0 8px 24px -12px rgba(29,34,24,.25);
  --serif:Georgia,"Iowan Old Style","Palatino Linotype",Palatino,serif;
  --sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
}
:root[data-theme="dark"]{
  --paper:#12150e; --card:#1b1f15; --ink:#e8ebdc; --muted:#a2a894; --line:#333926;
  --accent:#a9c283; --accent-2:#bfd69c; --on-accent:#12150e; --tint:#252c1b;
  --brass:#dcb04f; --ok:#8fcb9d; --ok-bg:#1d3826; --bad:#ec9184; --bad-bg:#40201b;
  --shadow:0 1px 0 rgba(0,0,0,.4), 0 8px 24px -12px rgba(0,0,0,.7);
}
*{box-sizing:border-box;margin:0;padding:0}
html{-webkit-text-size-adjust:100%}
body{background:var(--paper);color:var(--ink);font-family:var(--sans);line-height:1.55;min-height:100vh;
  padding-bottom:48px;transition:background-color .2s,color .2s}
button{font:inherit;color:inherit;cursor:pointer;border:0;background:none}
button:disabled{cursor:default}
:focus-visible{outline:3px solid var(--brass);outline-offset:2px;border-radius:6px}
[hidden]{display:none!important}

/* ---------- top bar ---------- */
.top{display:flex;align-items:center;justify-content:space-between;gap:12px;max-width:1080px;margin:0 auto;padding:14px 16px}
.brand{display:flex;align-items:center;gap:12px;min-width:0}
.mark{min-width:52px;height:38px;padding:0 8px;border-radius:8px;background:var(--accent);color:var(--on-accent);
  display:grid;place-items:center;font-family:var(--serif);font-weight:700;font-size:13px;flex:none;letter-spacing:.04em}
.brand b{display:block;font-family:var(--serif);font-size:1.02rem;line-height:1.2}
.brand span{font-size:.8rem;color:var(--muted)}
.icon-btn{border:1px solid var(--line);border-radius:10px;padding:8px 12px;font-size:.85rem;font-weight:600;background:var(--card)}
.icon-btn:hover{border-color:var(--accent)}

main{max-width:1080px;margin:0 auto;padding:4px 16px}

/* ---------- buttons ---------- */
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:11px 18px;border-radius:10px;
  font-weight:650;font-size:.95rem;border:1.5px solid var(--line);background:var(--card);transition:transform .08s,border-color .15s,background .15s}
.btn:hover:not(:disabled){border-color:var(--accent)}
.btn:active:not(:disabled){transform:translateY(1px)}
.btn:disabled{opacity:.45}
.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--on-accent)}
.btn.primary:hover:not(:disabled){background:var(--accent-2);border-color:var(--accent-2)}
.btn.danger{border-color:var(--bad);color:var(--bad)}
.btn.small{padding:7px 12px;font-size:.85rem}

/* ---------- home ---------- */
.home{max-width:720px;margin:12px auto 0;display:grid;gap:18px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:22px;box-shadow:var(--shadow)}
.home h1{font-family:var(--serif);font-size:1.7rem;line-height:1.2;margin-bottom:6px}
.lead{color:var(--muted);max-width:56ch}
.field{margin-top:20px}
.field>.lab{display:block;font-weight:650;font-size:.92rem;margin-bottom:8px}
.seg{display:grid;gap:8px}
.seg.three{grid-template-columns:repeat(3,1fr)}
.seg.two{grid-template-columns:repeat(2,1fr)}
@media(max-width:560px){.seg.three{grid-template-columns:1fr}}
.seg label{position:relative;display:block}
.seg input{position:absolute;opacity:0;inset:0;cursor:pointer}
.seg .opt{display:block;border:1.5px solid var(--line);border-radius:10px;padding:11px 13px;background:var(--paper);height:100%}
.seg .opt b{display:block;font-size:.95rem}
.seg .opt small{color:var(--muted);font-size:.8rem;line-height:1.35;display:block;margin-top:2px}
.seg input:checked+.opt{border-color:var(--accent);background:var(--tint);box-shadow:inset 0 0 0 1px var(--accent)}
.seg input:focus-visible+.opt{outline:3px solid var(--brass);outline-offset:2px}
.start-row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:24px}
.start-row .hint{color:var(--muted);font-size:.85rem}

.resume{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;border-left:5px solid var(--brass)}
.resume b{font-family:var(--serif);font-size:1.05rem}
.resume p{color:var(--muted);font-size:.88rem}

.quick{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
@media(max-width:560px){.quick{grid-template-columns:1fr}}
.quick .btn{justify-content:space-between;text-align:left;padding:13px 15px}
.quick .n{font-variant-numeric:tabular-nums;background:var(--tint);border-radius:999px;padding:1px 10px;font-size:.85rem}

.stats-row{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;text-align:center}
.stats-row div{padding:6px}
.stats-row b{display:block;font-family:var(--serif);font-size:1.6rem;line-height:1.2;font-variant-numeric:tabular-nums}
.stats-row span{font-size:.8rem;color:var(--muted)}
.history{margin-top:14px;display:flex;align-items:flex-end;gap:5px;height:56px}
.history i{flex:1;background:var(--accent);opacity:.75;border-radius:3px 3px 0 0;min-height:3px}
.hist-cap{font-size:.78rem;color:var(--muted);margin-top:6px}
.link{color:var(--muted);text-decoration:underline;font-size:.85rem;padding:4px}
.link:hover{color:var(--bad)}

/* ---------- quiz ---------- */
.quiz{display:grid;grid-template-columns:minmax(0,1fr) 290px;gap:18px;align-items:start;margin-top:6px}
@media(max-width:900px){.quiz{grid-template-columns:1fr}}
.bar{grid-column:1/-1;display:flex;flex-wrap:wrap;align-items:center;gap:10px}
.bar .grow{flex:1;min-width:140px}
.track{height:8px;background:var(--line);border-radius:99px;overflow:hidden}
.fill{height:100%;background:var(--accent);width:0;transition:width .25s}
.bar .meta{display:flex;justify-content:space-between;font-size:.85rem;color:var(--muted);margin-top:5px}
.chip{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);background:var(--card);border-radius:99px;
  padding:5px 12px;font-size:.85rem;font-weight:650;font-variant-numeric:tabular-nums}
.chip.warn{border-color:var(--bad);color:var(--bad)}
.chip.live{min-width:70px;justify-content:center}
.live-score{display:flex;gap:6px}
.live-score .ok{color:var(--ok)} .live-score .bad{color:var(--bad)}

.qcard{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:24px;box-shadow:var(--shadow)}
.qhead{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:12px;color:var(--muted);font-size:.85rem}
.flag{border:1px solid var(--line);border-radius:8px;padding:5px 10px;font-size:.82rem;font-weight:600}
.flag[aria-pressed="true"]{border-color:var(--brass);background:var(--tint);color:var(--brass)}
.qtext{font-family:var(--serif);font-size:1.3rem;line-height:1.45;margin-bottom:20px;max-width:68ch}
.opts{display:grid;gap:10px}
.option{display:flex;gap:12px;align-items:flex-start;text-align:left;width:100%;padding:13px 14px;border:1.5px solid var(--line);
  border-radius:11px;background:var(--paper);transition:border-color .15s,background .15s}
.option:hover:not(:disabled){border-color:var(--accent);background:var(--tint)}
.option .let{flex:none;width:28px;height:28px;border-radius:7px;border:1.5px solid var(--line);display:grid;place-items:center;
  font-weight:700;font-size:.85rem;background:var(--card)}
.option .txt{flex:1;padding-top:2px;overflow-wrap:anywhere}
.option .tag{flex:none;font-size:.76rem;font-weight:700;padding:2px 8px;border-radius:99px;margin-top:3px;white-space:nowrap}
.option.picked{border-color:var(--accent);background:var(--tint);box-shadow:inset 0 0 0 1px var(--accent)}
.option.picked .let{background:var(--accent);color:var(--on-accent);border-color:var(--accent)}
.option.right{border-color:var(--ok);background:var(--ok-bg)}
.option.right .let{background:var(--ok);color:var(--ok-bg);border-color:var(--ok)}
.option.right .tag{background:var(--ok);color:var(--ok-bg)}
.option.wrong{border-color:var(--bad);background:var(--bad-bg)}
.option.wrong .let{background:var(--bad);color:var(--bad-bg);border-color:var(--bad)}
.option.wrong .tag{background:var(--bad);color:var(--bad-bg)}
.fb{margin-top:16px;padding:12px 14px;border-radius:10px;font-weight:600;min-height:0}
.fb:empty{display:none}
.fb.ok{background:var(--ok-bg);color:var(--ok)} .fb.bad{background:var(--bad-bg);color:var(--bad)}
.fb.info{background:var(--tint);color:var(--ink)}
.qfoot{display:flex;justify-content:space-between;gap:10px;margin-top:22px;flex-wrap:wrap}
.kbd{margin-top:14px;font-size:.78rem;color:var(--muted)}
.kbd kbd{font-family:inherit;border:1px solid var(--line);border-bottom-width:2px;border-radius:5px;padding:0 6px;background:var(--card)}
@media(max-width:700px){.kbd{display:none}.qcard{padding:18px}.qtext{font-size:1.15rem}}

.map{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;box-shadow:var(--shadow);position:sticky;top:12px}
@media(max-width:900px){.map{position:static}}
.map h2{font-family:var(--serif);font-size:1rem;display:flex;justify-content:space-between;margin-bottom:12px}
.map h2 span{font-family:var(--sans);font-size:.82rem;color:var(--muted);font-weight:500}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(38px,1fr));gap:6px}
.cell{position:relative;height:38px;border:1.5px solid var(--line);border-radius:8px;font-size:.82rem;font-weight:650;
  background:var(--paper);font-variant-numeric:tabular-nums}
.cell.done{background:var(--tint);border-color:var(--accent)}
.cell.ok{background:var(--ok-bg);border-color:var(--ok);color:var(--ok)}
.cell.bad{background:var(--bad-bg);border-color:var(--bad);color:var(--bad)}
.cell.cur{outline:3px solid var(--brass);outline-offset:1px}
.cell.fl::after{content:"";position:absolute;top:-1px;right:-1px;border-style:solid;border-width:0 12px 12px 0;
  border-color:transparent var(--brass) transparent transparent;border-top-right-radius:7px}
.legend{display:flex;flex-wrap:wrap;gap:8px 14px;margin-top:12px;font-size:.76rem;color:var(--muted)}
.legend i{display:inline-block;width:11px;height:11px;border-radius:3px;border:1.5px solid var(--line);vertical-align:-1px;margin-right:4px}
.legend .l-ok{background:var(--ok-bg);border-color:var(--ok)} .legend .l-bad{background:var(--bad-bg);border-color:var(--bad)}
.legend .l-done{background:var(--tint);border-color:var(--accent)} .legend .l-fl{background:var(--brass);border-color:var(--brass)}
.map-actions{display:grid;gap:8px;margin-top:16px}

/* ---------- result ---------- */
.result{max-width:820px;margin:12px auto 0;display:grid;gap:18px}
.score{display:flex;flex-wrap:wrap;gap:22px;align-items:center}
.ring{position:relative;width:132px;height:132px;flex:none}
.ring svg{width:100%;height:100%;transform:rotate(-90deg)}
.ring circle{fill:none;stroke-width:11}
.ring .bg{stroke:var(--line)}
.ring .fg{stroke:var(--accent);stroke-linecap:round;transition:stroke-dashoffset .8s ease}
.ring .pct{position:absolute;inset:0;display:grid;place-items:center;font-family:var(--serif);font-size:1.9rem;font-weight:700}
.score h2{font-family:var(--serif);font-size:1.5rem;line-height:1.25}
.score p{color:var(--muted)}
.nums{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:20px;text-align:center}
@media(max-width:560px){.nums{grid-template-columns:repeat(2,1fr)}}
.nums div{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:10px 6px}
.nums b{display:block;font-family:var(--serif);font-size:1.5rem;line-height:1.2;font-variant-numeric:tabular-nums}
.nums span{font-size:.8rem;color:var(--muted)}
.nums .ok b{color:var(--ok)} .nums .bad b{color:var(--bad)}
.res-actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:20px}
.filters{display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 14px}
.filters button{border:1.5px solid var(--line);border-radius:99px;padding:5px 13px;font-size:.84rem;font-weight:600;background:var(--paper)}
.filters button[aria-pressed="true"]{background:var(--accent);color:var(--on-accent);border-color:var(--accent)}
.review{display:grid;gap:12px;list-style:none}
.review li{border:1px solid var(--line);border-left-width:5px;border-radius:10px;padding:13px 15px;background:var(--paper)}
.review li.ok{border-left-color:var(--ok)} .review li.bad{border-left-color:var(--bad)} .review li.skip{border-left-color:var(--brass)}
.review h3{font-family:var(--serif);font-size:1rem;line-height:1.4;margin-bottom:8px}
.review p{font-size:.9rem;margin-top:4px;overflow-wrap:anywhere}
.review .a-ok{color:var(--ok)} .review .a-bad{color:var(--bad)} .review .a-skip{color:var(--brass)}
.empty{color:var(--muted);padding:14px 0}

/* ---------- dialog & toast ---------- */
dialog{border:1px solid var(--line);border-radius:14px;background:var(--card);color:var(--ink);padding:22px;max-width:420px;width:calc(100% - 32px);box-shadow:0 20px 50px rgba(0,0,0,.35)}
dialog::backdrop{background:rgba(10,12,6,.55)}
dialog p{margin-bottom:18px}
dialog .row{display:flex;gap:10px;justify-content:flex-end;flex-wrap:wrap}
.toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);background:var(--ink);color:var(--paper);padding:10px 16px;border-radius:10px;font-size:.9rem;z-index:99}

@media(prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
@media print{.top,.map,.qfoot,.res-actions,.filters,.icon-btn{display:none!important}body{background:#fff}}
</style>
</head>
<body>

<header class="top">
  <div class="brand">
    <div class="mark" aria-hidden="true">@@MARK_HTML@@</div>
    <div>
      <b>@@TITLE_HTML@@</b>
      <span id="subtitle">Oflayn test tizimi</span>
    </div>
  </div>
  <button class="icon-btn" id="btnTheme" type="button" aria-label="Mavzuni almashtirish">Tungi rejim</button>
</header>

<main>
  <!-- ===== Bosh sahifa ===== -->
  <section class="home" id="home" aria-labelledby="homeTitle">
    <div class="panel resume" id="resumeBox" hidden>
      <div>
        <b>Tugallanmagan test bor</b>
        <p id="resumeInfo"></p>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button class="btn primary" id="btnResume" type="button">Davom ettirish</button>
        <button class="btn" id="btnDiscard" type="button">Bekor qilish</button>
      </div>
    </div>

    <div class="panel">
      <h1 id="homeTitle">Testni sozlang</h1>
      <p class="lead">Savollar va javob variantlari har safar aralashtiriladi. Natijalaringiz shu qurilmada saqlanadi.</p>

      <div class="field">
        <span class="lab" id="labMode">Rejim</span>
        <div class="seg three" role="radiogroup" aria-labelledby="labMode">
          <label><input type="radio" name="mode" value="practice" checked><span class="opt"><b>Mashq</b><small>Javob darhol tekshiriladi</small></span></label>
          <label><input type="radio" name="mode" value="exam"><span class="opt"><b>Imtihon</b><small>Taymer bor, natija oxirida</small></span></label>
          <label><input type="radio" name="mode" value="study"><span class="opt"><b>Yodlash</b><small>Toʻgʻri javob koʻrsatilib turadi</small></span></label>
        </div>
      </div>

      <div class="field">
        <span class="lab" id="labCount">Savollar soni</span>
        <div class="seg three" role="radiogroup" aria-labelledby="labCount" id="countSeg"></div>
      </div>

      <div class="field">
        <span class="lab" id="labOrder">Savollar tartibi</span>
        <div class="seg two" role="radiogroup" aria-labelledby="labOrder">
          <label><input type="radio" name="order" value="random" checked><span class="opt"><b>Tasodifiy</b></span></label>
          <label><input type="radio" name="order" value="seq"><span class="opt"><b>Ketma-ket</b></span></label>
        </div>
      </div>

      <div class="start-row">
        <button class="btn primary" id="btnStart" type="button">Testni boshlash</button>
        <span class="hint" id="startHint"></span>
      </div>
    </div>

    <div class="quick" id="quick">
      <button class="btn" id="btnWeak" type="button"><span>Zaif savollar</span><span class="n" id="nWeak">0</span></button>
      <button class="btn" id="btnFlagged" type="button"><span>Belgilangan savollar</span><span class="n" id="nFlagged">0</span></button>
    </div>

    <div class="panel" id="statsPanel">
      <div class="stats-row">
        <div><b id="stAttempts">0</b><span>urinish</span></div>
        <div><b id="stBest">—</b><span>eng yaxshi natija</span></div>
        <div><b id="stLast">—</b><span>oxirgi natija</span></div>
      </div>
      <div class="history" id="history" aria-hidden="true"></div>
      <div class="hist-cap" id="histCap"></div>
      <div style="margin-top:12px"><button class="link" id="btnReset" type="button">Statistikani tozalash</button></div>
    </div>
  </section>

  <!-- ===== Test ===== -->
  <section class="quiz" id="quiz" hidden aria-label="Test">
    <div class="bar">
      <button class="btn small" id="btnExit" type="button">‹ Chiqish</button>
      <div class="grow">
        <div class="track"><div class="fill" id="fill"></div></div>
        <div class="meta"><span id="pCount">0 / 0 javob berildi</span><span id="pMode"></span></div>
      </div>
      <div class="live-score" id="liveScore"></div>
      <span class="chip live" id="timer" hidden>00:00</span>
    </div>

    <article class="qcard">
      <div class="qhead">
        <span id="qNum"></span>
        <button class="flag" id="btnFlag" type="button" aria-pressed="false">Belgilash</button>
      </div>
      <h2 class="qtext" id="qText"></h2>
      <div class="opts" id="opts" role="group" aria-labelledby="qText"></div>
      <div class="fb" id="fb" role="status" aria-live="polite"></div>
      <div class="qfoot">
        <button class="btn" id="btnPrev" type="button">‹ Oldingi</button>
        <button class="btn primary" id="btnNext" type="button">Keyingi ›</button>
      </div>
      <p class="kbd"><kbd>A</kbd> <kbd>B</kbd> <kbd>V</kbd> <kbd>G</kbd> yoki <kbd>1</kbd>–<kbd>4</kbd> variant tanlash · <kbd>←</kbd> <kbd>→</kbd> savollar orasida · <kbd>F</kbd> belgilash</p>
    </article>

    <aside class="map" aria-label="Savollar xaritasi">
      <h2>Savollar xaritasi <span id="mapSum"></span></h2>
      <div class="grid" id="grid"></div>
      <div class="legend" id="legend"></div>
      <div class="map-actions">
        <button class="btn primary" id="btnFinish" type="button">Testni yakunlash</button>
      </div>
    </aside>
  </section>

  <!-- ===== Natija ===== -->
  <section class="result" id="result" hidden aria-labelledby="resTitle">
    <div class="panel">
      <div class="score">
        <div class="ring">
          <svg viewBox="0 0 120 120" aria-hidden="true"><circle class="bg" cx="60" cy="60" r="52"/><circle class="fg" id="ringFg" cx="60" cy="60" r="52" stroke-dasharray="326.7" stroke-dashoffset="326.7"/></svg>
          <div class="pct" id="resPct">0%</div>
        </div>
        <div>
          <h2 id="resTitle">Test yakunlandi</h2>
          <p id="resSub"></p>
        </div>
      </div>
      <div class="nums">
        <div><b id="rTotal">0</b><span>jami savol</span></div>
        <div class="ok"><b id="rOk">0</b><span>toʻgʻri</span></div>
        <div class="bad"><b id="rBad">0</b><span>xato</span></div>
        <div><b id="rSkip">0</b><span>javobsiz</span></div>
      </div>
      <div class="res-actions">
        <button class="btn primary" id="btnRetryWrong" type="button">Xatolarni qayta ishlash</button>
        <button class="btn" id="btnAgain" type="button">Yangi test</button>
        <button class="btn" id="btnCopy" type="button">Natijani nusxalash</button>
        <button class="btn" id="btnPrint" type="button">Chop etish</button>
      </div>
    </div>
    <div class="panel">
      <h2 style="font-family:var(--serif);margin-bottom:12px">Javoblar tahlili</h2>
      <div class="filters" id="filters" role="group" aria-label="Filtr"></div>
      <ol class="review" id="review"></ol>
    </div>
  </section>
</main>

<dialog id="dlg"><p id="dlgMsg"></p><div class="row"><button class="btn" id="dlgNo" type="button">Yoʻq</button><button class="btn primary" id="dlgYes" type="button">Ha</button></div></dialog>

<script>
"use strict";
/* Savollar bazasi: o[0] — toʻgʻri javob. Variantlar test vaqtida aralashtiriladi. */
const QUESTIONS = @@QUESTIONS@@;

const BY = Object.fromEntries(QUESTIONS.map(q => [q.id, q]));
const LET = ["A", "B", "V", "G"];
const TITLE = @@TITLE_JSON@@;
const SIG = "@@SIG@@";
const KEY = "@@KEY@@";
const MODE_NAME = { practice: "Mashq", exam: "Imtihon", study: "Yodlash" };

/* ---------- xotira (localStorage bloklangan boʻlsa ham ishlayveradi) ---------- */
let mem = null;
function blank(){ return { theme: null, stats: { attempts: 0, best: null, last: null, history: [] }, weak: {}, flags: {}, session: null }; }
function load(){
  try { const raw = localStorage.getItem(KEY); if (raw) return Object.assign(blank(), JSON.parse(raw)); } catch (e) {}
  return blank();
}
function save(){ try { localStorage.setItem(KEY, JSON.stringify(mem)); } catch (e) {} }
mem = load();
if (mem.session && mem.session.sig !== SIG) { mem.session = null; save(); }

/* ---------- yordamchilar ---------- */
const $ = id => document.getElementById(id);
function h(tag, cls, text){ const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
function shuffle(a){ const c = a.slice(); for (let i = c.length - 1; i > 0; i--){ const j = Math.floor(Math.random() * (i + 1)); [c[i], c[j]] = [c[j], c[i]]; } return c; }
function fmt(sec){ sec = Math.max(0, Math.round(sec)); const m = Math.floor(sec / 60), s = sec % 60; return String(m).padStart(2, "0") + ":" + String(s).padStart(2, "0"); }
function fmtLong(sec){ sec = Math.round(sec); const m = Math.floor(sec / 60), s = sec % 60; return m ? `${m} daq ${s} s` : `${s} s`; }
function show(view){ ["home", "quiz", "result"].forEach(v => $(v).hidden = v !== view); window.scrollTo(0, 0); }
let toastT;
function toast(msg){ const t = h("div", "toast", msg); t.setAttribute("role", "status"); document.body.appendChild(t); clearTimeout(toastT); toastT = setTimeout(() => t.remove(), 2200); }
function ask(msg, yes = "Ha", no = "Yoʻq"){
  return new Promise(res => {
    const d = $("dlg"); $("dlgMsg").textContent = msg; $("dlgYes").textContent = yes; $("dlgNo").textContent = no;
    const done = v => { d.close(); $("dlgYes").onclick = $("dlgNo").onclick = null; res(v); };
    $("dlgYes").onclick = () => done(true); $("dlgNo").onclick = () => done(false);
    d.oncancel = () => res(false);
    if (d.showModal) d.showModal(); else res(window.confirm(msg));
  });
}

/* ---------- mavzu ---------- */
function applyTheme(){
  const t = mem.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  document.documentElement.dataset.theme = t;
  $("btnTheme").textContent = t === "dark" ? "Kunduzgi rejim" : "Tungi rejim";
}
$("btnTheme").onclick = () => { mem.theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark"; save(); applyTheme(); };

/* ---------- bosh sahifa ---------- */
const TOTAL = QUESTIONS.length;
const COUNTS = [10, 25, TOTAL];
function buildCounts(){
  const seg = $("countSeg"); seg.textContent = "";
  COUNTS.forEach((n, i) => {
    const l = h("label"); const r = h("input"); r.type = "radio"; r.name = "count"; r.value = n; if (i === COUNTS.length - 1) r.checked = true;
    const o = h("span", "opt"); o.appendChild(h("b", null, i === COUNTS.length - 1 ? `Hammasi (${n})` : `${n} ta`));
    l.append(r, o); seg.appendChild(l); r.onchange = updateHint;
  });
}
const val = name => document.querySelector(`input[name="${name}"]:checked`).value;
function updateHint(){
  const mode = val("mode"), n = +val("count");
  $("startHint").textContent = mode === "exam" ? `Imtihon vaqti: ${n} daqiqa` : mode === "study" ? "Ball hisoblanmaydi" : "";
}
document.querySelectorAll('input[name="mode"]').forEach(r => r.onchange = updateHint);

function renderHome(){
  $("subtitle").textContent = `Oflayn test tizimi · ${TOTAL} ta savol`;
  const s = mem.stats;
  $("stAttempts").textContent = s.attempts;
  $("stBest").textContent = s.best == null ? "—" : s.best + "%";
  $("stLast").textContent = s.last == null ? "—" : s.last + "%";
  const hist = $("history"); hist.textContent = "";
  s.history.slice(-14).forEach(p => { const b = h("i"); b.style.height = Math.max(4, p) + "%"; b.title = p + "%"; hist.appendChild(b); });
  hist.hidden = !s.history.length;
  $("histCap").textContent = s.history.length ? "Oxirgi urinishlar natijasi" : "Birinchi testni yakunlaganingizdan soʻng natijalar shu yerda koʻrinadi.";
  const nw = Object.keys(mem.weak).filter(id => BY[id]).length, nf = Object.keys(mem.flags).filter(id => BY[id]).length;
  $("nWeak").textContent = nw; $("nFlagged").textContent = nf;
  $("btnWeak").disabled = !nw; $("btnFlagged").disabled = !nf;
  const ses = mem.session;
  $("resumeBox").hidden = !ses;
  if (ses){
    const answered = Object.keys(ses.ans).length;
    $("resumeInfo").textContent = `${MODE_NAME[ses.mode]} · ${answered} / ${ses.ids.length} savolga javob berilgan` + (ses.mode === "exam" ? ` · qolgan vaqt ${fmt(ses.left)}` : "");
  }
  updateHint();
}
function goHome(){ stopTimer(); session = null; renderHome(); show("home"); }

/* ---------- sessiya ---------- */
let session = null, timerId = null, lastTick = 0;

function startSession(mode, ids, opts = {}){
  const perm = {}; ids.forEach(id => perm[id] = shuffle(BY[id].o.map((_, i) => i)));
  session = { sig: SIG, mode, ids, perm, ans: {}, i: 0, spent: 0, limit: mode === "exam" ? ids.length * 60 : 0, left: mode === "exam" ? ids.length * 60 : 0, seen: {} };
  openSession();
}
function openSession(){
  mem.session = session; save();
  show("quiz"); renderQuiz(); startTimer();
}
function pickIds(count, order){
  let ids = QUESTIONS.map(q => q.id);
  if (order === "random") ids = shuffle(ids);
  return ids.slice(0, count);
}
$("btnStart").onclick = () => startSession(val("mode"), pickIds(+val("count"), val("order")));
$("btnWeak").onclick = () => startSession("practice", shuffle(Object.keys(mem.weak).filter(id => BY[id])).map(Number));
$("btnFlagged").onclick = () => startSession("practice", shuffle(Object.keys(mem.flags).filter(id => BY[id])).map(Number));
$("btnResume").onclick = () => { session = mem.session; openSession(); };
$("btnDiscard").onclick = async () => { if (await ask("Tugallanmagan testni oʻchirib tashlaymizmi?")){ mem.session = null; save(); renderHome(); } };

/* ---------- taymer ---------- */
function startTimer(){
  stopTimer(); lastTick = Date.now();
  $("timer").hidden = session.mode === "study";
  paintTimer();
  timerId = setInterval(() => {
    const now = Date.now(), dt = Math.min(2, (now - lastTick) / 1000); lastTick = now;
    session.spent += dt;
    if (session.mode === "exam"){
      session.left -= dt;
      if (session.left <= 0){ session.left = 0; paintTimer(); finish(true); return; }
    }
    paintTimer();
    if (Math.floor(session.spent) % 5 === 0) save();
  }, 1000);
}
function stopTimer(){ if (timerId){ clearInterval(timerId); timerId = null; } }
function paintTimer(){
  const t = $("timer");
  if (session.mode === "exam"){ t.textContent = "⏱ " + fmt(session.left); t.classList.toggle("warn", session.left <= 60); }
  else { t.textContent = "⏱ " + fmt(session.spent); t.classList.remove("warn"); }
}

/* ---------- savolni koʻrsatish ---------- */
const curId = () => session.ids[session.i];
const isRight = id => session.ans[id] === 0;

function renderQuiz(){
  const s = session, id = curId(), q = BY[id], mode = s.mode;
  const chosen = s.ans[id], has = chosen !== undefined;
  s.seen[id] = 1;

  $("qNum").textContent = `Savol ${s.i + 1} / ${s.ids.length}`;
  $("qText").textContent = q.q;
  $("pMode").textContent = MODE_NAME[mode];
  const flagged = !!mem.flags[id];
  $("btnFlag").setAttribute("aria-pressed", flagged); $("btnFlag").textContent = flagged ? "Belgilangan ✓" : "Belgilash";

  const box = $("opts"); box.textContent = "";
  const locked = mode === "study" || (mode === "practice" && has);
  s.perm[id].forEach((orig, pos) => {
    const b = h("button", "option"); b.type = "button"; b.disabled = locked; b.dataset.pos = pos;
    b.append(h("span", "let", LET[pos]), h("span", "txt", q.o[orig]));
    let tag = null;
    if (mode === "study" && orig === 0){ b.classList.add("right"); tag = "Toʻgʻri javob"; }
    else if (mode === "practice" && has){
      if (orig === 0){ b.classList.add("right"); tag = "Toʻgʻri javob"; }
      else if (orig === chosen){ b.classList.add("wrong"); tag = "Sizning javobingiz"; }
    } else if (mode === "exam" && has && orig === chosen) b.classList.add("picked");
    if (tag) b.appendChild(h("span", "tag", tag));
    b.setAttribute("aria-pressed", mode === "exam" ? String(has && orig === chosen) : "false");
    if (!locked) b.onclick = () => choose(pos);
    box.appendChild(b);
  });

  const fb = $("fb"); fb.className = "fb"; fb.textContent = "";
  if (mode === "practice" && has){
    if (chosen === 0){ fb.classList.add("ok"); fb.textContent = "Toʻgʻri. Barakalla!"; }
    else { fb.classList.add("bad"); fb.textContent = `Notoʻgʻri. Toʻgʻri javob: ${LET[s.perm[id].indexOf(0)]}`; }
  } else if (mode === "study"){ fb.classList.add("info"); fb.textContent = "Yodlash rejimi: toʻgʻri javob belgilab qoʻyilgan."; }

  $("btnPrev").disabled = s.i === 0;
  const last = s.i === s.ids.length - 1;
  $("btnNext").textContent = last ? (mode === "study" ? "Tugatish" : "Yakunlash") : "Keyingi ›";
  renderProgress(); renderMap(); save();
}

function renderProgress(){
  const s = session, n = s.ids.length, a = Object.keys(s.ans).length;
  $("pCount").textContent = s.mode === "study" ? `${Object.keys(s.seen).length} / ${n} koʻrildi` : `${a} / ${n} javob berildi`;
  $("fill").style.width = (s.mode === "study" ? Object.keys(s.seen).length / n : a / n) * 100 + "%";
  const ls = $("liveScore"); ls.textContent = "";
  if (s.mode === "practice"){
    const ok = s.ids.filter(id => s.ans[id] === 0).length, bad = a - ok;
    const c1 = h("span", "chip ok", "✓ " + ok), c2 = h("span", "chip bad", "✕ " + bad);
    c1.title = "Toʻgʻri"; c2.title = "Xato"; ls.append(c1, c2);
  }
}

function renderMap(){
  const s = session, g = $("grid"); g.textContent = "";
  s.ids.forEach((id, idx) => {
    const c = h("button", "cell", String(idx + 1)); c.type = "button";
    const has = s.ans[id] !== undefined;
    if (s.mode === "practice" && has) c.classList.add(s.ans[id] === 0 ? "ok" : "bad");
    else if (s.mode === "exam" && has) c.classList.add("done");
    else if (s.mode === "study" && s.seen[id]) c.classList.add("done");
    if (idx === s.i) { c.classList.add("cur"); c.setAttribute("aria-current", "true"); }
    if (mem.flags[id]) c.classList.add("fl");
    c.setAttribute("aria-label", `Savol ${idx + 1}` + (has ? ", javob berilgan" : "") + (mem.flags[id] ? ", belgilangan" : ""));
    c.onclick = () => go(idx);
    g.appendChild(c);
  });
  $("mapSum").textContent = s.mode === "study" ? "" : `${Object.keys(s.ans).length} / ${s.ids.length}`;
  const L = $("legend"); L.textContent = "";
  const items = s.mode === "practice" ? [["l-ok", "toʻgʻri"], ["l-bad", "xato"], ["l-fl", "belgilangan"]]
              : s.mode === "exam" ? [["l-done", "javob berilgan"], ["l-fl", "belgilangan"]]
              : [["l-done", "koʻrilgan"], ["l-fl", "belgilangan"]];
  items.forEach(([cls, t]) => { const sp = h("span"); const i = h("i", cls); sp.append(i, t); L.appendChild(sp); });
  $("btnFinish").textContent = s.mode === "study" ? "Mashqni tugatish" : "Testni yakunlash";
}

function go(i){ if (i < 0 || i >= session.ids.length) return; session.i = i; renderQuiz(); }
function choose(pos){
  const s = session, id = curId(), orig = s.perm[id][pos];
  if (s.mode === "study") return;
  if (s.mode === "practice"){ if (s.ans[id] !== undefined) return; s.ans[id] = orig; }
  else { if (s.ans[id] === orig) delete s.ans[id]; else s.ans[id] = orig; }
  renderQuiz();
}
function toggleFlag(){
  const id = curId();
  if (mem.flags[id]) delete mem.flags[id]; else mem.flags[id] = 1;
  renderQuiz();
}
$("btnFlag").onclick = toggleFlag;
$("btnPrev").onclick = () => go(session.i - 1);
$("btnNext").onclick = () => { if (session.i === session.ids.length - 1) finish(false); else go(session.i + 1); };
$("btnFinish").onclick = () => finish(false);
$("btnExit").onclick = () => { stopTimer(); save(); goHome(); };

document.addEventListener("keydown", e => {
  if ($("quiz").hidden || e.ctrlKey || e.metaKey || e.altKey || $("dlg").open) return;
  const k = e.key.toLowerCase();
  const map = { a: 0, b: 1, v: 2, g: 3, "1": 0, "2": 1, "3": 2, "4": 3 };
  if (k in map){ const id = curId(); if (map[k] < session.perm[id].length) choose(map[k]); }
  else if (e.key === "ArrowRight") go(session.i + 1);
  else if (e.key === "ArrowLeft") go(session.i - 1);
  else if (k === "f") toggleFlag();
});

/* ---------- yakunlash va natija ---------- */
let lastResult = null;
async function finish(auto){
  const s = session;
  if (s.mode === "study"){ stopTimer(); mem.session = null; save(); toast("Yodlash tugadi"); goHome(); return; }
  const unanswered = s.ids.filter(id => s.ans[id] === undefined).length;
  if (!auto){
    const msg = unanswered ? `${unanswered} ta savolga javob berilmagan. Baribir yakunlaysizmi?` : "Testni yakunlaysizmi?";
    if (!(await ask(msg, "Yakunlash", "Davom etish"))) return;
  }
  stopTimer();
  const ok = s.ids.filter(id => s.ans[id] === 0).length;
  const bad = s.ids.filter(id => s.ans[id] !== undefined && s.ans[id] !== 0).length;
  const total = s.ids.length, pct = Math.round(ok / total * 100);
  s.ids.forEach(id => { if (s.ans[id] === undefined) return; if (s.ans[id] === 0) delete mem.weak[id]; else mem.weak[id] = 1; });
  const st = mem.stats; st.attempts++; st.last = pct; st.best = st.best == null ? pct : Math.max(st.best, pct);
  st.history.push(pct); st.history = st.history.slice(-30);
  lastResult = { s, ok, bad, skip: total - ok - bad, total, pct, auto };
  mem.session = null; save();
  renderResult(); show("result");
}

function grade(p){
  if (p >= 86) return ["Aʼlo natija", "5 baho"];
  if (p >= 71) return ["Yaxshi natija", "4 baho"];
  if (p >= 56) return ["Qoniqarli natija", "3 baho"];
  return ["Yana tayyorlanish kerak", "56% dan past"];
}
let filter = "all";
function renderResult(){
  const r = lastResult, [title, sub] = grade(r.pct);
  $("resTitle").textContent = title;
  $("resSub").textContent = `${sub} · sarflangan vaqt: ${fmtLong(r.s.spent)}` + (r.auto ? " · vaqt tugadi" : "") + ` · ${MODE_NAME[r.s.mode]}`;
  $("resPct").textContent = r.pct + "%";
  $("rTotal").textContent = r.total; $("rOk").textContent = r.ok; $("rBad").textContent = r.bad; $("rSkip").textContent = r.skip;
  const C = 2 * Math.PI * 52, fg = $("ringFg");
  fg.style.strokeDashoffset = C; requestAnimationFrame(() => requestAnimationFrame(() => fg.style.strokeDashoffset = C * (1 - r.pct / 100)));
  $("btnRetryWrong").hidden = r.bad + r.skip === 0;
  filter = r.bad + r.skip ? "wrong" : "all";
  renderReview();
}
function statusOf(id){ const a = lastResult.s.ans[id]; return a === undefined ? "skip" : a === 0 ? "ok" : "bad"; }
function renderReview(){
  const r = lastResult, F = $("filters"); F.textContent = "";
  const defs = [["all", "Barchasi", r.total], ["wrong", "Xato va javobsiz", r.bad + r.skip], ["flag", "Belgilangan", r.s.ids.filter(id => mem.flags[id]).length]];
  defs.forEach(([k, t, n]) => { const b = h("button", null, `${t} (${n})`); b.type = "button"; b.setAttribute("aria-pressed", filter === k); b.onclick = () => { filter = k; renderReview(); }; F.appendChild(b); });
  const list = $("review"); list.textContent = "";
  const rows = r.s.ids.map((id, i) => [id, i]).filter(([id]) => filter === "all" || (filter === "wrong" && statusOf(id) !== "ok") || (filter === "flag" && mem.flags[id]));
  if (!rows.length){ const li = h("li", "empty", "Bu boʻlimda savol yoʻq."); li.style.border = "0"; list.appendChild(li); return; }
  rows.forEach(([id, i]) => {
    const q = BY[id], st = statusOf(id), a = r.s.ans[id];
    const li = h("li", st); li.appendChild(h("h3", null, `${i + 1}. ${q.q}`));
    if (st === "skip") li.appendChild(h("p", "a-skip", "Javob berilmagan"));
    if (st === "bad") li.appendChild(h("p", "a-bad", "Sizning javobingiz: " + q.o[a]));
    li.appendChild(h("p", "a-ok", (st === "ok" ? "Sizning javobingiz (toʻgʻri): " : "Toʻgʻri javob: ") + q.o[0]));
    list.appendChild(li);
  });
}
$("btnRetryWrong").onclick = () => {
  const r = lastResult, ids = r.s.ids.filter(id => statusOf(id) !== "ok");
  startSession("practice", shuffle(ids));
};
$("btnAgain").onclick = goHome;
$("btnPrint").onclick = () => window.print();
$("btnCopy").onclick = async () => {
  const r = lastResult;
  const txt = `${TITLE} — test\nRejim: ${MODE_NAME[r.s.mode]}\nNatija: ${r.pct}% (${r.ok} / ${r.total})\nXato: ${r.bad}, javobsiz: ${r.skip}\nVaqt: ${fmtLong(r.s.spent)}`;
  try { await navigator.clipboard.writeText(txt); toast("Nusxalandi"); }
  catch (e) { const ta = h("textarea"); ta.value = txt; document.body.appendChild(ta); ta.select(); try { document.execCommand("copy"); toast("Nusxalandi"); } catch (_) { toast("Nusxalab boʻlmadi"); } ta.remove(); }
};
$("btnReset").onclick = async () => {
  if (!(await ask("Barcha natijalar, zaif va belgilangan savollar oʻchiriladi. Davom etamizmi?", "Oʻchirish", "Bekor qilish"))) return;
  const t = mem.theme; mem = blank(); mem.theme = t; save(); renderHome(); toast("Statistika tozalandi");
};

/* ---------- ishga tushirish ---------- */
applyTheme(); buildCounts(); renderHome(); show("home");
</script>
</body>
</html>
'''


if __name__ == "__main__":
    sys.exit(main())
