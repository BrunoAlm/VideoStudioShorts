"""Fill a brand kit from the business's website and/or Instagram page: name, about, @, phone, colors, font and logo.
Whatever it cannot find stays empty: the form then asks the owner for it."""
import base64, collections, colorsys, http.client, ipaddress, re, socket, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import parse_qs, urljoin, urlsplit

FONTS = ["Montserrat", "Poppins", "Bebas Neue", "Playfair Display", "Inter"]  # the player's fonts (brands.FONTS)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
PAGE_MAX, CSS_MAX, LOGO_MAX = 3 << 20, 1 << 20, 3 << 20
WANT = ["name", "about", "handle", "whatsapp", "colors", "font", "logo"]  # the kit fields a page can give
IG_SKIP = {"p", "reel", "reels", "explore", "accounts", "stories", "tv", "direct", "about", "legal", "developer"}


# ---------- fetching: public http(s) only ----------
def _public(url):
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname: return False
    try: addrs = {i[4][0] for i in socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))}
    except (OSError, UnicodeError): return False
    return bool(addrs) and all(_global(a) for a in addrs)


def _global(addr): return ipaddress.ip_address(addr.split("%")[0]).is_global


class _Pinned(http.client.HTTPConnection):
    """Checks the address it actually connected to, before any byte goes out: a name that answered a public address to
    _public() and a private one now (DNS rebinding) is dropped here."""
    def connect(self):
        super().connect()
        if not _global(self.sock.getpeername()[0]):
            self.sock.close(); raise urllib.error.URLError("private address")


class _PinnedTLS(http.client.HTTPSConnection, _Pinned): pass  # HTTPSConnection.connect -> _Pinned.connect -> TLS


class _H(urllib.request.HTTPHandler):
    def http_open(self, req): return self.do_open(_Pinned, req)


class _HS(urllib.request.HTTPSHandler):
    def https_open(self, req): return self.do_open(_PinnedTLS, req, context=self._context)


class _Redir(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, hdrs, newurl):
        if not _public(newurl): raise urllib.error.URLError("redirect to a private address")
        return super().redirect_request(req, fp, code, msg, hdrs, newurl)


def fetch(url, limit):
    """(final url, content type, bytes) of a public page, at most limit bytes."""
    if not _public(url): raise ValueError("not a public address")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"})
    with urllib.request.build_opener(_Redir, _H, _HS).open(req, timeout=10) as r:
        return r.geturl(), r.headers.get_content_type(), r.read(limit)


def normalize(link):
    """A typed site or @: 'padariasol.com.br', '@padariasol', 'instagram.com/padariasol' -> a full URL, else None."""
    s = str(link or "").strip()
    if re.fullmatch(r"@[\w.]{1,30}", s): s = "https://www.instagram.com/" + s[1:] + "/"
    if not re.match(r"https?://", s, re.I): s = "https://" + s
    u = urlsplit(s)
    return s if u.hostname and "." in u.hostname and " " not in s else None


# ---------- reading a page ----------
class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta, self.links, self.hrefs, self.css, self.imgs, self.text, self.title = {}, [], [], [], [], [], ""
        self._in = None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if a.get("style"): self.css.append(a["style"])
        if tag == "meta" and a.get("content"):
            for k in ("property", "name", "itemprop"):
                if a.get(k): self.meta.setdefault(a[k].lower(), a["content"].strip())
        elif tag == "link": self.links.append(a)
        elif tag == "a" and a.get("href"): self.hrefs.append(a["href"])
        elif tag == "img": self.imgs.append(a)
        if tag in ("style", "title", "script"): self._in = tag

    def handle_endtag(self, tag):
        if tag == self._in: self._in = None

    def handle_data(self, data):
        if self._in == "style": self.css.append(data)
        elif self._in == "title": self.title += data
        elif self._in is None and len(self.text) < 4000: self.text.append(data)


def _hex(c):
    c = c.lower()
    return "#" + "".join(ch * 2 for ch in c[1:]) if len(c) == 4 else c[:7]


def colors_of(css, theme=None):
    """[main, dark, light] picked from CSS colors by how often they appear; None where nothing fits."""
    n = collections.Counter()
    for m in re.finditer(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", css): n[_hex(m[0])] += 1
    for m in re.finditer(r"rgba?\(\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})\s*(?:[,/]\s*([\d.]+%?))?", css):
        if m[4] and not m[4].endswith("%") and float(m[4]) < 0.5: continue  # a faint overlay is not a brand color
        n["#%02x%02x%02x" % tuple(min(255, int(x)) for x in m.group(1, 2, 3))] += 1
    hls = {c: colorsys.rgb_to_hls(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))) for c in n}
    vivid = [c for c in n if hls[c][2] > 0.35 and 0.18 < hls[c][1] < 0.82]
    main = theme if theme and theme in hls and hls[theme][2] > 0.35 else None
    main = main or (max(vivid, key=lambda c: n[c] * (1 + hls[c][2])) if vivid else None)
    dark = [c for c in n if hls[c][1] < 0.22]
    light = [c for c in n if hls[c][1] > 0.9]
    return [main, max(dark, key=n.get) if dark else None, max(light, key=n.get) if light else None]


JUNK = re.compile(r"^(inherit|initial|unset|sans-serif|serif|monospace|system-ui|-apple-system|blinkmacsystemfont|arial|helvetica|segoe ui|roboto)$|icon|icomoon|mono|awesome|glyph|emoji|symbol|slick|swiper", re.I)
SERIF = re.compile(r"serif|playfair|lora|merriweather|garamond|georgia|times|libre baskerville|cormorant|dm serif|prata|crimson", re.I)
SERIF_NOT = re.compile(r"sans", re.I)
DISPLAY = re.compile(r"bebas|oswald|anton|league gothic|condensed|fjalla|teko|archivo black|alfa slab", re.I)
ROUND = re.compile(r"poppins|nunito|quicksand|comfortaa|varela|fredoka|baloo|rubik|dm sans|outfit", re.I)
GEO = re.compile(r"montserrat|raleway|josefin|futura|gotham|lato|work sans|kanit|urbanist", re.I)


def font_of(css, gfonts):
    """(the font the site uses, the closest of the player's fonts) or (None, None)."""
    names = []
    for m in re.finditer(r"font-family\s*:\s*([^;}{]+)", css):
        f = re.sub(r"\s*!important", "", m[1]).split(",")[0].strip().strip("'\"")
        if f and not f.startswith("var(") and not JUNK.search(f): names.append(f)
    if not names and not gfonts: return None, None
    found = gfonts[0] if gfonts else collections.Counter(names).most_common(1)[0][0]  # a loaded Google font is the brand's choice
    for f in FONTS:
        if f.lower() == found.lower(): return found, f
    if DISPLAY.search(found): return found, "Bebas Neue"
    if SERIF.search(found) and not SERIF_NOT.search(found): return found, "Playfair Display"
    if ROUND.search(found): return found, "Poppins"
    if GEO.search(found): return found, "Montserrat"
    return found, "Inter"


def phone_of(hrefs, text):
    """A WhatsApp or phone number, BR style when it is one: '(19) 99999-0000'."""
    raw = None
    for h in hrefs:
        u = urlsplit(h)
        if "wa.me" in (u.hostname or ""): raw = u.path.strip("/")
        elif "whatsapp" in h.lower(): raw = (parse_qs(u.query).get("phone") or [None])[0]
        if raw: break
    raw = raw or next((h[4:] for h in hrefs if h.lower().startswith("tel:")), None)
    if not raw:
        m = re.search(r"\(?\b\d{2}\)?\s?9?\d{4}[-\s.]?\d{4}\b", " ".join(text))
        raw = m and m[0]
    d = re.sub(r"\D", "", raw or "")
    if not 8 <= len(d) <= 15: return ""
    if d.startswith("55") and len(d) in (12, 13): d = d[2:]
    if d.startswith("0"): return f"{d[:4]} {d[4:-4]} {d[-4:]}"  # 0800 / 0300: no area code
    if len(d) in (10, 11): return f"({d[:2]}) {d[2:-4]}-{d[-4:]}"
    return "+" + d if len(d) > 11 else d


def handle_of(url):
    u = urlsplit(url)
    if not (u.hostname or "").endswith("instagram.com"): return ""
    p = [x for x in u.path.split("/") if x]
    return "@" + p[0] if p and p[0].lower() not in IG_SKIP and re.fullmatch(r"[\w.]{1,30}", p[0]) else ""


def _clean_name(t):
    t = re.split(r"\s+[|\-–—•·:]\s+", t or "")[0].strip()
    return re.sub(r"\s*\(@[\w.]+\).*$", "", t)[:40]


def name_of(cands, host):
    """The business name: the title part that matches the domain ("Nubank" on nubank.com.br), else the first candidate."""
    key = re.sub(r"[^a-z0-9]", "", (host or "").removeprefix("www.").split(".")[0].lower())
    parts = [x.strip() for t in cands if t for x in re.split(r"\s+[|\-–—•·:]\s+|\s*\(@", t) if x.strip()]
    flat = lambda x: re.sub(r"[^a-z0-9]", "", x.lower().encode("ascii", "ignore").decode())
    hit = next((x for x in parts if key and flat(x) and (flat(x) in key or key in flat(x))), None)
    return (hit or _clean_name(next((t for t in cands if t), "")))[:40]


def parse(html, base):
    """Everything a page tells about the business. CSS from linked stylesheets is added by scan()."""
    p = _Page()
    try: p.feed(html); p.close()
    except Exception: pass  # a broken page still gives what was read before the break
    m, ig = p.meta, handle_of(base)
    out = {"name": name_of([m.get("og:site_name"), m.get("application-name"), p.title.strip(), m.get("og:title")], ig[1:] if ig else urlsplit(base).hostname),
           "about": m.get("og:description") or m.get("description") or "", "site": "", "handle": ig}
    if ig:  # Instagram: "Name (@x) • Instagram photos and videos"; the bio, when given, is the quoted part
        q = re.search(r':\s*"(.+)"\s*$', out["about"], re.S)
        out["about"] = q[1] if q else ""
    else:
        out["site"] = urlsplit(base).hostname.removeprefix("www.")
        out["handle"] = next((h for h in map(handle_of, (urljoin(base, x) for x in p.hrefs)) if h), "")
    out["about"] = re.sub(r"\s+", " ", out["about"]).strip()[:1000]
    out["whatsapp"] = "" if ig else phone_of(p.hrefs, p.text)
    rels = lambda a: (a.get("rel") or "").lower().split()
    logos = [urljoin(base, i.get("src")) for i in p.imgs if i.get("src") and re.search(r"logo", " ".join((i.get("src"), i.get("alt", ""), i.get("class", ""), i.get("id", ""))), re.I)]
    logos += [urljoin(base, l["href"]) for l in p.links if l.get("href") and "apple-touch-icon" in rels(l)]
    logos += [urljoin(base, m[k]) for k in ("og:image", "og:image:url", "twitter:image") if m.get(k)]
    logos += [urljoin(base, l["href"]) for l in p.links if l.get("href") and "icon" in rels(l) and re.search(r"(\d{3})x", l.get("sizes", ""))]
    if ig: logos = [urljoin(base, m[k]) for k in ("og:image",) if m.get(k)]  # the profile picture
    out["logos"] = [u for u in dict.fromkeys(logos) if not re.search(r"\.(svg|ico)(\?|$)", u, re.I)][:4]
    out["sheets"] = [urljoin(base, l["href"]) for l in p.links if l.get("href") and "stylesheet" in rels(l)]
    out["theme"] = _hex(m["theme-color"]) if re.fullmatch(r"#[0-9a-fA-F]{3}|#[0-9a-fA-F]{6}", m.get("theme-color", "")) else None
    out["css"] = "\n".join(p.css)
    out["gfonts"] = [f.split(":")[0].replace("+", " ") for s in out["sheets"] if "fonts.googleapis.com" in s
                     for f in parse_qs(urlsplit(s).query).get("family", []) for f in f.split("|")]
    return out


def scan(link):
    """{"found": {...kit fields...}, "missing": [...]} or {"error": ...}. Network errors become a plain message."""
    url = normalize(link)
    if not url: return {"error": "Esse link não parece um site nem um @ do Instagram."}
    try:
        final, ctype, body = fetch(url, PAGE_MAX)
        if ctype not in ("text/html", "application/xhtml+xml"): raise ValueError(ctype)
    except Exception:
        return {"error": "Não consegui abrir esse link. Preencha os campos abaixo."}
    r = parse(body.decode("utf-8", "replace"), final)
    css = r["css"]
    for s in [s for s in r["sheets"] if "fonts.googleapis.com" not in s][:4]:  # the site's own CSS, where the brand colors live
        try: css += "\n" + fetch(s, CSS_MAX)[2].decode("utf-8", "replace")
        except Exception: pass
    colors = colors_of(css, r["theme"])
    found_font, font = font_of(css, r["gfonts"])
    logo = None
    for u in r["logos"]:
        try:
            _, t, b = fetch(u, LOGO_MAX)
            if t in ("image/png", "image/jpeg", "image/webp") and len(b) > 400:
                logo = {"data": f"data:{t};base64," + base64.b64encode(b).decode(), "ext": {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[t]}
                break
        except Exception: pass
    ig = bool(handle_of(final))
    if logo: logo["from"] = "instagram" if ig else "site"
    if ig:  # logged out, Instagram shows its own page: its name, colors and font are not the brand's
        colors, font = [None] * 3, None
        if r["name"].lower() == "instagram": r["name"] = ""
    found = {k: r[k] for k in ("name", "about", "handle", "whatsapp", "site") if r[k]}
    if any(colors): found["colors"] = colors
    if font: found["font"], found["font_found"] = font, found_font
    if logo: found["logo"] = logo
    return {"found": found, "missing": [k for k in WANT if k not in found], "from": "instagram" if ig else "site"}


def scan_all(links):
    """scan() of each link (the site and the Instagram, read at once), merged: the site's colors, font and logo first,
    the Instagram fills the gaps; the @ is the Instagram link the owner gave. "from" lists the kinds read, "failed" the
    links that could not be read. All failed: the first one's error."""
    links = [l for l in dict.fromkeys(str(l or "").strip() for l in links) if l][:3]
    if not links: return {"error": "Cole o link do site ou do Instagram da empresa."}
    with ThreadPoolExecutor(len(links)) as ex: rs = list(ex.map(scan, links))
    ok = sorted((r for r in rs if "error" not in r), key=lambda r: r["from"] == "instagram")
    if not ok: return rs[0]
    found = {}
    for r in ok:
        for k, v in r["found"].items(): found.setdefault(k, v)
    ig = next((r["found"]["handle"] for r in ok if r["from"] == "instagram" and r["found"].get("handle")), None)
    if ig: found["handle"] = ig
    return {"found": found, "missing": [k for k in WANT if k not in found], "from": sorted({r["from"] for r in ok}),
            "failed": [l for l, r in zip(links, rs) if "error" in r]}


if __name__ == "__main__":
    html = """<html><head><title>Padaria Sol | Pães artesanais</title><meta name="description" content="Padaria artesanal no centro.">
      <meta name="theme-color" content="#e07a1f"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Lora:wght@400;700&display=swap">
      <link rel="apple-touch-icon" href="/a.png"><style>body{color:#222;background:#fffaf2} .b{background:#e07a1f}</style></head>
      <body><img src="/img/logo-sol.png" alt="Padaria Sol"><a href="https://wa.me/5519999990000">Zap</a>
      <a href="https://instagram.com/padariasol/">ig</a><a href="https://www.instagram.com/p/xyz/">post</a></body></html>"""
    r = parse(html, "https://www.padariasol.com.br/")
    assert r["name"] == "Padaria Sol" and r["about"] == "Padaria artesanal no centro." and r["site"] == "padariasol.com.br", r
    assert r["handle"] == "@padariasol" and r["whatsapp"] == "(19) 99999-0000", r
    assert r["logos"][:2] == ["https://www.padariasol.com.br/img/logo-sol.png", "https://www.padariasol.com.br/a.png"], r["logos"]
    assert colors_of(r["css"], r["theme"]) == ["#e07a1f", "#222222", "#fffaf2"], colors_of(r["css"], r["theme"])
    assert font_of(r["css"], r["gfonts"]) == ("Lora", "Playfair Display")
    assert font_of("h1{font-family:'Bebas Neue',sans-serif}", []) == ("Bebas Neue", "Bebas Neue")
    assert font_of("a{font-family:icomoon!important}b{font-family:SFMono-Regular}", []) == (None, None)
    ig = parse('<meta property="og:title" content="Padaria Sol (@padariasol) • Instagram photos and videos">'
               '<meta property="og:description" content="1,234 Followers, 5 Following, 80 Posts - Padaria Sol (@padariasol) on Instagram: &quot;Pão quente às 7h&quot;">'
               '<meta property="og:image" content="https://cdn.x/p.jpg">', "https://www.instagram.com/padariasol/")
    assert ig["name"] == "Padaria Sol" and ig["handle"] == "@padariasol" and ig["about"] == "Pão quente às 7h" and ig["logos"] == ["https://cdn.x/p.jpg"], ig
    assert normalize("@padariasol") == "https://www.instagram.com/padariasol/" and normalize("padariasol.com.br") == "https://padariasol.com.br"
    assert normalize("oi tudo bem") is None and not _public("http://127.0.0.1/") and not _public("http://192.168.0.1/") and not _public("file:///c:/x")
    assert name_of(["Somos incansáveis", "Nubank - Conta digital"], "nubank.com.br") == "Nubank" and name_of(["Home | Padaria Sol"], "x.com") == "Home"
    assert phone_of(["tel:08008870463"], []) == "0800 887 0463"
    assert phone_of(["tel:+55 (11) 3333-4444"], []) == "(11) 3333-4444" and phone_of([], ["Ligue 19 98888-7777"]) == "(19) 98888-7777"
    with socket.create_server(("127.0.0.1", 0)) as srv:  # past _public() (a rebound name), the connection itself refuses
        try: urllib.request.build_opener(_H).open(f"http://127.0.0.1:{srv.getsockname()[1]}/", timeout=3); raise AssertionError("pin")
        except urllib.error.URLError as e: assert "private" in str(e.reason), e
    real = scan  # scan_all without the network: a site, its Instagram, a dead link
    scan = lambda l: {"x.com": {"found": {"name": "X", "colors": ["#111111", None, None], "handle": "@old"}, "from": "site"},
                      "@x": {"found": {"name": "X ig", "about": "Bolos", "handle": "@x"}, "from": "instagram"}}.get(l, {"error": "nope"})
    m = scan_all(["@x", "x.com", "x.com", "", "bad"])
    assert m["found"] == {"name": "X", "colors": ["#111111", None, None], "handle": "@x", "about": "Bolos"}, m
    assert m["from"] == ["instagram", "site"] and m["failed"] == ["bad"] and "about" not in m["missing"], m
    assert scan_all(["bad"]) == {"error": "nope"} and "error" in scan_all(["", None])
    scan = real
    print("BRANDSCAN_OK")
