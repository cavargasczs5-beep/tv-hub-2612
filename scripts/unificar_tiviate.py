from __future__ import annotations

import base64
import concurrent.futures
import datetime as dt
import gzip
import hashlib
import html
import json
import os
import re
import ssl
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

OUTPUT_MAIN = Path("tv_unificada.m3u")
OUTPUT_BACKUP = Path("catalogo_respaldo.m3u")
CACHE_DIR = Path("cache")
LOGO_CACHE_FILE = CACHE_DIR / "logos_cache.json"
EPG_CACHE_FILE = CACHE_DIR / "epg_cache.json"

MIN_VALID_CHANNELS = 50
MAX_EPG_URLS = 12
FETCH_TIMEOUT = 60
FETCH_RETRIES = 2
PROBE_TIMEOUT = 12
PROBE_SEGMENTS = 3

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

SOURCES: List[Tuple[int, str, str]] = [
    (1, "IPTV-SV", "https://raw.githubusercontent.com/JMigue85/IPTV-SV/refs/heads/main/IPTVSV.m3u"),
    (2, "iptv-org-spa", "https://iptv-org.github.io/iptv/languages/spa.m3u"),
    (3, "tdtchannels", "https://www.tdtchannels.com/lists/tv.m3u8"),
    (4, "m3u-cl", "https://www.m3u.cl/lista/total.m3u"),
    (5, "telechancho", "https://telechancho.github.io/telechancho-iptv/telechancho-infinity.m3u"),
]

BASE_EPG_URLS: List[str] = [
    "https://epgshare01.online",
    "https://epgshare01.online",
    "https://epgshare01.online",
    "https://epgshare01.online",
    "https://epgshare01.online",
    "https://epgshare01.online",
    "https://epgshare01.online",
    "https://epgshare01.online",
    "https://epgshare01.online",
]

EXTRA_EPG_TEMPLATES: List[str] = [
    "https://epg.lat{iso}.xml.gz",
    "https://iptv-epg.org{iso}.xml.gz",
]

EPG_COUNTRY_ISOS: Tuple[str, ...] = (
    "ec", "ar", "bo", "br", "cl", "co", "cr", "cu",
    "do", "es", "gt", "hn", "mx", "ni", "pa", "pe",
    "pr", "py", "sv", "uy", "ve", "us2",
)
BRAND_PLATFORM_GROUPS: List[str] = [
    "HBO / Cinemax",
    "Universal",
    "Warner Bros.",
    "A&E Networks",
    "AMC Networks",
    "Sony Pictures",
    "NBC Universal",
    "Paramount Global",
    "The Walt Disney Company",
    "Discovery",
    "Telemundo",
    "Univision",
    "Estrella Media",
    "Albavisión",
    "Starz",
    "BBC",
    "ENT",
    "FMH",
    "MXC / Max tv",
    "Miami TV",
    "ESPN / Fox Sports",
    "Claro Video / DGO",
    "Tigo Sports",
    "DAZN",
    "Sky",
    "Depor Global",
    "MediaPro / Gol",
    "Noticias Internacionales",
    "Redes Religiosas",
    "Acontra+ / FlixOlé",
    "Amazon / Apple TV+",
    "Canela.TV / FreeTV",
    "Crunchyroll / YouTube TV",
    "DistroTV / Plex",
    "LG / Samsung",
    "Mercado Play",
    "Mitele FAST",
    "Paramount+",
    "Pluto TV",
    "Rakuten / Run:time",
    "Redes FAST",
    "Rlaxx TV / Xiaomi TV+",
    "Roku / Xumo",
    "RTVE Play / Atresplayer FAST",
    "Tivify / Agile TV FAST",
    "Tubi / ViX",
]

COUNTRY_CONTINENT_GROUPS: List[str] = [
    "Ecuador",
    "Argentina América",
    "Argentina Clarín / Artear",
    "Argentina Pramer / Claxson",
    "Argentina Telefe",
    "Argentina",
    "Bolivia Red ADVenir",
    "Bolivia",
    "Brasil Globo",
    "Brasil Nuevo Tiempo",
    "Brasil Record",
    "Brasil SBT",
    "Brasil",
    "Chile CHV / Vytal Group",
    "Chile Megamedia",
    "Chile Multimedios",
    "Chile TVN",
    "Chile",
    "Colombia OAL",
    "Colombia Valorem",
    "Colombia",
    "España Atresmedia",
    "España COPE / TRECE",
    "España Love TV",
    "España Mediaset",
    "España Movistar+",
    "España Prisa / LOS40",
    "España RTVE",
    "España Squirrel / BOM",
    "España Nacionales",
    "España FORTA / Autonómicas",
    "España Locales",
    "España TDT Demarcaciones",
    "México Azteca",
    "México Imagen",
    "México Multimedios",
    "México Televisa",
    "México SPR / Públicos",
    "México",
    "Paraguay",
    "Perú",
    "Perú ATV",
    "Perú América",
    "Uruguay",
    "Venezuela Cisneros",
    "Venezuela Venevisión",
    "Venezuela",
    "Costa Rica Repretel",
    "Costa Rica Teletica",
    "Costa Rica",
    "El Salvador Megavisión",
    "El Salvador RSM / TCS",
    "El Salvador",
    "Guatemala TV Chichicasteca",
    "Guatemala",
    "Honduras",
    "Nicaragua",
    "Panamá",
    "Puerto Rico",
    "República Dominicana Telemicro",
    "República Dominicana Telenord",
    "República Dominicana",
    "Aruba / Belice",
    "Cuba",
    "Curazao / Sint Maarten",
    "Centroamérica / Caribe",
    "Estados Unidos",
    "Canadá",
    "Europa",
    "Asia",
    "África",
    "Oceanía",
]

GENERAL_GROUPS: List[str] = [
    "Anime y Animación",
    "Ciencia y Tecnología",
    "Cine y Películas",
    "Clásicos y Cine Retro",
    "Cocina y Gastronomía",
    "Comedia y Humor",
    "Comunitarios y Universitarios",
    "Cultura y Arte",
    "Cumbia, Salsa y Tropical",
    "Deportes",
    "Documentales",
    "Educación",
    "Entretenimiento y Variedades",
    "Esports y Gaming",
    "Eventos y PPV",
    "Infantil y Juvenil",
    "Institucionales y Parlamentos",
    "Locales y Regionales",
    "Motor y Automovilismo",
    "Música",
    "Naturaleza y Vida Silvestre",
    "Noticias",
    "Publicidad y Compras",
    "Radio",
    "Religión y Espiritualidad",
    "Retro",
    "Salud y Bienestar",
    "Series",
    "Telenovelas",
    "Viajes y Turismo",
    "General",
]

ALL_GROUPS: List[str] = (
    BRAND_PLATFORM_GROUPS + COUNTRY_CONTINENT_GROUPS + GENERAL_GROUPS
)
GROUP_ORDER: Dict[str, int] = {name: idx for idx, name in enumerate(ALL_GROUPS)}
INVISIBLE_CHARS_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\xa0]")
MULTISPACE_RE = re.compile(r"\s+")
EDGE_SEP_RE = re.compile(r"^[\s|/\\\-–—:;,.'´`]+|[\s|/\\\-–—:;,.'´`]+$")

QUALITY_TOKEN_RE = re.compile(
    r"(?i)(?:\(\s*(?:2160p|1440p|1080[pi]|720p|576[pi]|540p|480[pi]|432p|406p|404p|384p|360p|352p|349p|288p|240p|214p|1280p|614p|608p|718p|712p|768p|fhd|uhd|4k|hd|sd|hevc|auto)\s*\)"
    r"|\[\s*(?:2160p|1440p|1080[pi]|720p|576[pi]|540p|480[pi]|360p|240p|fhd|uhd|4k|hd|sd|hevc|auto)\s*\])"
)
TRAILING_QUALITY_RE = re.compile(r"(?i)(?:\s+(?:FHD|UHD|4K|HD|SD|HEVC))+$")
STATUS_BRACKET_RE = re.compile(
    r"(?i)\[\s*(?:opc\.?\s*\d+|v\d+|no\s*24\s*/?\s*7?|not\s*24\s*/?\s*7?|geo[- ]?blocked|inestable|youtube|dailymotion|twitch|kick|sub(?:\s*/\s*ia\s*dub)?|en\s*/\s*lat|latino)\s*\]"
    r"|\(\s*(?:opc\.?\s*\d+|v\d+|no\s*24\s*/?\s*7?|not\s*24\s*/?\s*7?|geo[- ]?blocked|inestable)\s*\)"
)
LANG_TAG_RE = re.compile(
    r"(?i)(?:\[\s*(?:en|es|fr|pt|de|it|ar|nl|pl|ro)\s*\]|\(\s*(?:en|es|fr|pt|de|it|ar|nl|pl|ro)\s*\)|\s+(?:EN|FR|PT|DE|IT|AR|NL|PL|RO)$)"
)
COUNTRY_PAREN_RE = re.compile(
    r"(?i)[\(\[]\s*(?:"
    r"ecuador|argentina|bolivia|brasil|brazil|chile|colombia|espa[ñn]a|spain|"
    r"m[eé]xico|mexico|paraguay|per[uú]|peru|uruguay|venezuela|costa\s+rica|"
    r"el\s+salvador|guatemala|honduras|nicaragua|panam[aá]|panama|puerto\s+rico|"
    r"rep[uú]blica\s+dominicana|rep\.?\s*dominicana|dominican\s+republic|"
    r"cuba|estados\s+unidos|ee\.?\s*uu\.?|usa|united\s+states|canad[aá]|canada|"
    r"aruba|belice|belize|curazao|curacao|sint\s+maarten|guinea\s+ecuatorial|"
    r"equatorial\s+guinea|alemania|germany|francia|france|italia|italy|"
    r"reino\s+unido|uk|china|jap[oó]n|japan|corea\s+del\s+sur|rusia|russia|"
    r"am[eé]rica\s+latina|latinoam[eé]rica|latam|internacional|international"
    r")\s*[\)\]]"
)
UNRESOLVED_MACRO_RE = re.compile(
    r"(?i)(?:\[(?:CACHEBUSTER|DEVICE_ID|IP|UA|US_PRIVACY|GDPR|IFA_TYPE|APP_BUNDLE|CONTENT_ID|DEVICE_TYPE|DNS|LMT|%?UA%?)\]"
    r"|%5B(?:CACHEBUSTER|DEVICE_ID|IP|UA|US_PRIVACY|GDPR|IFA_TYPE|APP_BUNDLE|CONTENT_ID|DEVICE_TYPE|DNS|LMT|%25UA%25)%5D"
    r"|\{[A-Z0-9_%-]+\}|%7B[A-Z0-9_%-]+%7D|\$\{[^}]+\}|%24%7B[^%]+%7D)"
)
NON_DIRECT_HOST_RE = re.compile(
    r"(?i)(?:^|\.)(?:youtube\.com|youtu\.be|dailymotion\.com|dai\.ly|twitch\.tv|kick\.com|tinyurl\.com|bit\.ly|t\.co|is\.gd)$"
)
TRACKING_PARAMS: Set[str] = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "playlistm3ucl", "sense", "chiletv",
}
PRIVATE_IP_RE = re.compile(
    r"^(?:127\.|10\.|0\.|169\.254\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.)"
)
EXT_TYPO_RE = re.compile(r"(?i)(\.m3u8)u+(?=$|[/?#])|(/index)\.m3u(?=$|\?)")
ATTR_RE = re.compile(r'([A-Za-z0-9_-]+)\s*=\s*"([^"]*)"')
EXP_PARAM_NAMES: Set[str] = {"exp", "expires", "validto"}


@dataclass
class ChannelEntry:
    source_rank: int
    source_name: str
    raw_title: str
    clean_name: str
    tvg_id: str = ""
    tvg_name: str = ""
    tvg_logo: str = ""
    raw_group: str = ""
    url: str = ""
    vlc_opts: List[str] = field(default_factory=list)
    kodi_props: List[str] = field(default_factory=list)
    country_iso: str = ""
    lang_code: str = ""
    scope_tag: str = "Nac"
    target_group: str = "General"
    sub_iso: str = ""
    direct_playable: bool = True
    expired: bool = False
    probe_ok: bool = False
    probe_speed: float = 0.0
    probe_latency: float = 999.0
    probe_bandwidth: int = 0
    probe_height: int = 0
    probe_adaptive: bool = False
    final_url: str = ""
    discard_reason: str = ""
def normalize_nfc(text: str) -> str:
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFC", text)
    cleaned = INVISIBLE_CHARS_RE.sub(" ", cleaned)
    return MULTISPACE_RE.sub(" ", cleaned).strip()


def fold_ascii(text: str) -> str:
    nfc = normalize_nfc(text)
    decomposed = unicodedata.normalize("NFKD", nfc)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower()


def clean_channel_name(raw_title: str, tvg_name: str = "", tvg_id: str = "") -> str:
    candidate = normalize_nfc(raw_title or tvg_name)
    if not candidate and tvg_id:
        candidate = normalize_nfc(tvg_id.split("@", 1)[0].split(".", 1)[0])
    candidate = STATUS_BRACKET_RE.sub(" ", candidate)
    candidate = QUALITY_TOKEN_RE.sub(" ", candidate)
    candidate = COUNTRY_PAREN_RE.sub(" ", candidate)
    candidate = LANG_TAG_RE.sub(" ", candidate)
    candidate = MULTISPACE_RE.sub(" ", candidate).strip()
    candidate = EDGE_SEP_RE.sub("", candidate).strip()
    stripped = TRAILING_QUALITY_RE.sub("", candidate).strip()
    if stripped:
        candidate = EDGE_SEP_RE.sub("", stripped).strip()
    return candidate or normalize_nfc(raw_title)


def repair_extinf_line(line: str) -> Tuple[Dict[str, str], str]:
    body = normalize_nfc(line)
    if body.startswith("#EXTINF:"):
        body = body[len("#EXTINF:"):].strip()
    body = body.replace('"´,', '",').replace('"` ,', '",')
    in_quotes = False
    comma_idx = -1
    for i, ch in enumerate(body):
        if ch == '"' and (i == 0 or body[i - 1] != "\\"):
            in_quotes = not in_quotes
        elif ch == "," and not in_quotes:
            comma_idx = i
            break
    if comma_idx == -1:
        fixed = re.sub(
            r'group-title="([^"]+)"\s*([A-Za-z0-9¡¿])',
            r'group-title="\1",\2',
            body,
        )
        comma_idx = fixed.find(",")
        if comma_idx != -1:
            body = fixed
    if comma_idx != -1:
        meta_part = body[:comma_idx]
        title_part = body[comma_idx + 1:].strip()
    else:
        meta_part = body
        title_part = ""
    attrs: Dict[str, str] = {}
    for key, val in ATTR_RE.findall(meta_part):
        attrs[key.lower()] = normalize_nfc(val)
    return attrs, title_part


def decode_wrapped_base64_url(url: str) -> str:
    try:
        parsed = urllib.parse.urlsplit(url)
        qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=False)
    except Exception:
        return url
    for key in ("u", "url", "target"):
        vals = qs.get(key)
        if not vals:
            continue
        raw_val = vals[0].strip()
        padded = raw_val + "=" * ((4 - len(raw_val) % 4) % 4)
        for decoder in (base64.urlsafe_b64decode, base64.b64decode):
            try:
                decoded = decoder(padded).decode("utf-8", errors="strict").strip()
                if decoded.startswith(("http://", "https://")):
                    return decoded
            except Exception:
                continue
    return url


def sanitize_stream_url(raw_url: str) -> str:
    url = html.unescape(raw_url or "").strip()
    url = INVISIBLE_CHARS_RE.sub("", url)
    url = url.split("#", 1)[0].strip()
    url = decode_wrapped_base64_url(url)
    url = EXT_TYPO_RE.sub(lambda m: m.group(1) or (m.group(2) + ".m3u8"), url)
    try:
        parsed = urllib.parse.urlsplit(url)
    except Exception:
        return url
    if not parsed.scheme or not parsed.netloc:
        return url
    kept_pairs: List[str] = []
    if parsed.query:
        for chunk in parsed.query.split("&"):
            if not chunk:
                continue
            if "=" in chunk:
                k, v = chunk.split("=", 1)
                if UNRESOLVED_MACRO_RE.search(k) or UNRESOLVED_MACRO_RE.search(v):
                    continue
                kept_pairs.append(f"{k}={v}")
            else:
                if UNRESOLVED_MACRO_RE.search(chunk):
                    continue
                kept_pairs.append(chunk)
    new_query = "&".join(kept_pairs)
    path = parsed.path
    if len(path) > 1 and path.endswith("/") and not new_query:
        path = path.rstrip("/")
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, path, new_query, ""))


def is_url_expired(url: str) -> bool:
    now_utc = dt.datetime.now(dt.timezone.utc)
    try:
        parsed = urllib.parse.urlsplit(url)
        pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=False)
    except Exception:
        return False
    for k, v in pairs:
        if k.lower() not in EXP_PARAM_NAMES:
            continue
        val = v.strip()
        if re.fullmatch(r"\d{10,13}", val):
            if int(val[:10]) < int(now_utc.timestamp()):
                return True
        else:
            try:
                parsed_dt = dt.datetime.fromisoformat(val.replace("Z", "+00:00"))
                if parsed_dt.tzinfo is None:
                    parsed_dt = parsed_dt.replace(tzinfo=dt.timezone.utc)
                if parsed_dt < now_utc:
                    return True
            except Exception:
                pass
    return False


def is_direct_playable_url(url: str) -> bool:
    if not url.startswith(("http://", "https://")):
        return False
    try:
        parsed = urllib.parse.urlsplit(url)
    except Exception:
        return False
    host = (parsed.hostname or "").lower()
    if not host or host == "localhost" or PRIVATE_IP_RE.match(host):
        return False
    if NON_DIRECT_HOST_RE.search(host):
        return False
    if parsed.path.lower().endswith((".mpd", ".flv")):
        return False
    return True


def normalize_dedup_key(url: str, vlc_opts: Sequence[str], kodi_props: Sequence[str]) -> str:
    try:
        parsed = urllib.parse.urlsplit(url)
        scheme = parsed.scheme.lower()
        host = (parsed.hostname or "").lower()
        port = parsed.port
        if (scheme == "http" and port == 80) or (scheme == "https" and port == 443) or port is None:
            netloc = host
        else:
            netloc = f"{host}:{port}"
        path = parsed.path.rstrip("/") or "/"
        q_items = [
            (k, v)
            for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
            if k.lower() not in TRACKING_PARAMS
        ]
        q_items.sort()
        query = urllib.parse.urlencode(q_items)
        norm_url = urllib.parse.urlunsplit((scheme, netloc, path, query, ""))
    except Exception:
        norm_url = url.strip()
    headers = sorted(
        line.strip()
        for line in list(vlc_opts) + list(kodi_props)
        if any(tok in line.lower() for tok in ("referrer", "referer", "user-agent", "origin"))
    )
    return norm_url + "||" + "|".join(headers)
SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE


def decode_bytes_tolerant(raw: bytes, content_encoding: str = "") -> str:
    data = raw
    if "gzip" in (content_encoding or "").lower() or data[:2] == b"\x1f\x8b":
        try:
            data = gzip.decompress(data)
        except Exception:
            pass
    for enc in ("utf-8-sig", "utf-8"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def fetch_url_text(url: str, timeout: int = FETCH_TIMEOUT, retries: int = FETCH_RETRIES) -> Tuple[Optional[str], str]:
    last_err = ""
    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "*/*",
                "Accept-Encoding": "gzip",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
                raw = resp.read()
                encoding = resp.headers.get("Content-Encoding", "")
                final_url = resp.geturl() or url
                return decode_bytes_tolerant(raw, encoding), final_url
        except Exception as exc:
            last_err = str(exc)
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    print(f"[WARN] Fallo descargando {url}: {last_err}")
    return None, url


def is_html_error_page(text: str) -> bool:
    head = (text or "")[:512].lstrip().lower()
    return head.startswith(("<!doctype html", "<html", "<head", "<body"))


def is_valid_m3u_text(text: str) -> bool:
    if not text or is_html_error_page(text):
        return False
    return "#EXTM3U" in text[:4096].upper() or "#EXTINF:" in text


def normalize_epg_url(raw_url: str) -> str:
    url = html.unescape(raw_url or "").strip().strip("\"'")
    if not url.startswith(("http://", "https://")):
        return ""
    try:
        parsed = urllib.parse.urlsplit(url)
    except Exception:
        return ""
    host = (parsed.hostname or "").lower()
    if not host or host == "localhost" or PRIVATE_IP_RE.match(host):
        return ""
    scheme = parsed.scheme.lower()
    port = parsed.port
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443) or port is None:
        netloc = host
    else:
        netloc = f"{host}:{port}"
    path = parsed.path.rstrip("/") if parsed.path != "/" else "/"
    return urllib.parse.urlunsplit((scheme, netloc, path, parsed.query, ""))


def probe_epg_url(url: str) -> Optional[str]:
    candidates = [url]
    if url.startswith("http://"):
        candidates.insert(0, "https://" + url[len("http://"):])
    for cand in candidates:
        req = urllib.request.Request(
            cand,
            headers={"User-Agent": USER_AGENT, "Range": "bytes=0-1023"},
        )
        try:
            with urllib.request.urlopen(req, timeout=15, context=SSL_CTX) as resp:
                status = getattr(resp, "status", 200)
                if not (200 <= status < 400):
                    continue
                ctype = (resp.headers.get("Content-Type") or "").lower()
                sample = resp.read(1024)
                if "text/html" in ctype or sample.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
                    continue
                return cand
        except Exception:
            continue
    return None


def consolidate_epg_urls(extracted: Sequence[str]) -> List[str]:
    ordered_raw: List[str] = list(BASE_EPG_URLS) + list(extracted)
    for tpl in EXTRA_EPG_TEMPLATES:
        for iso in EPG_COUNTRY_ISOS:
            ordered_raw.append(tpl.format(iso=iso))
    dedup: Dict[str, str] = {}
    for raw in ordered_raw:
        norm = normalize_epg_url(raw)
        if not norm:
            continue
        key = re.sub(r"^https?://", "", norm.lower()).rstrip("/")
        if key not in dedup or (norm.startswith("https://") and dedup[key].startswith("http://")):
            dedup[key] = norm
    ranked = sorted(
        dedup.values(),
        key=lambda u: (
            0 if u in BASE_EPG_URLS else 1,
            0 if u.lower().endswith((".xml.gz", ".xml")) else 1,
        ),
    )
    validated: List[str] = []
    for cand in ranked:
        if len(validated) >= MAX_EPG_URLS:
            break
        ok_url = probe_epg_url(cand)
        if ok_url and ok_url not in validated:
            validated.append(ok_url)
    return validated
EPG_ATTR_RE = re.compile(r'(?i)\b(?:url-tvg|x-tvg-url)\s*=\s*"([^"]*)"')
HEADER_DIRECTIVE_RE = re.compile(
    r"(?i)^#(EXTVLCOPT|KODIPROP):(.+)$"
)


def extract_header_epg_urls(line: str) -> List[str]:
    found: List[str] = []
    for match in EPG_ATTR_RE.findall(line):
        for token in re.split(r"[,;\s]+", match.strip()):
            if token:
                found.append(token)
    return found


def dedup_directives(lines: Sequence[str]) -> List[str]:
    seen: Set[str] = set()
    out: List[str] = []
    for raw in lines:
        line = normalize_nfc(raw)
        if not line:
            continue
        m = HEADER_DIRECTIVE_RE.match(line)
        if not m:
            continue
        prefix, payload = m.group(1).upper(), m.group(2).strip()
        if "=" in payload:
            k, v = payload.split("=", 1)
            k_clean = k.strip()
            v_clean = urllib.parse.unquote(v.strip())
            line = f"#{prefix}:{k_clean}={v_clean}"
        key = line.lower()
        if key not in seen:
            seen.add(key)
            out.append(line)
    return out


def parse_m3u_source(
    source_rank: int,
    source_name: str,
    text: str,
) -> Tuple[List[ChannelEntry], List[str]]:
    entries: List[ChannelEntry] = []
    epg_urls: List[str] = []
    pending_attrs: Optional[Dict[str, str]] = None
    pending_title: str = ""
    pending_vlc: List[str] = []
    pending_kodi: List[str] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        upper = line.upper()
        if upper.startswith("#EXTM3U"):
            epg_urls.extend(extract_header_epg_urls(line))
            continue
        if upper.startswith("#EXTINF:"):
            pending_attrs, pending_title = repair_extinf_line(line)
            pending_vlc = []
            pending_kodi = []
            if pending_attrs.get("http-referrer"):
                ref = urllib.parse.unquote(pending_attrs["http-referrer"])
                pending_vlc.append(f"#EXTVLCOPT:http-referrer={ref}")
            if pending_attrs.get("http-user-agent"):
                ua = urllib.parse.unquote(pending_attrs["http-user-agent"])
                pending_vlc.append(f"#EXTVLCOPT:http-user-agent={ua}")
            continue
        if upper.startswith("#EXTVLCOPT:"):
            if pending_attrs is not None:
                pending_vlc.append(line)
            continue
        if upper.startswith("#KODIPROP:"):
            if pending_attrs is not None:
                pending_kodi.append(line)
            continue
        if line.startswith("#"):
            continue

        if pending_attrs is not None:
            stream_url = sanitize_stream_url(line)
            tvg_id = pending_attrs.get("tvg-id", "")
            tvg_name = pending_attrs.get("tvg-name", "")
            tvg_logo = pending_attrs.get("tvg-logo", "")
            raw_group = pending_attrs.get("group-title", "")
            clean_name = clean_channel_name(pending_title, tvg_name, tvg_id)
            vlc_clean = [d for d in dedup_directives(pending_vlc) if d.startswith("#EXTVLCOPT:")]
            kodi_clean = [d for d in dedup_directives(pending_kodi) if d.startswith("#KODIPROP:")]
            entry = ChannelEntry(
                source_rank=source_rank,
                source_name=source_name,
                raw_title=normalize_nfc(pending_title),
                clean_name=clean_name,
                tvg_id=tvg_id,
                tvg_name=tvg_name,
                tvg_logo=tvg_logo,
                raw_group=raw_group,
                url=stream_url,
                vlc_opts=vlc_clean,
                kodi_props=kodi_clean,
                direct_playable=is_direct_playable_url(stream_url),
                expired=is_url_expired(stream_url),
            )
            entries.append(entry)
            pending_attrs = None
            pending_title = ""
            pending_vlc = []
            pending_kodi = []

    return entries, epg_urls


def download_all_sources() -> Tuple[List[ChannelEntry], List[str]]:
    all_entries: List[ChannelEntry] = []
    all_epg: List[str] = []
    for rank, name, url in SOURCES:
        print(f"[INFO] Descargando fuente {rank} ({name})...")
        text, _ = fetch_url_text(url)
        if not text or not is_valid_m3u_text(text):
            print(f"[WARN] Fuente {name} vacía o inválida; se continúa con las demás.")
            continue
        parsed, epgs = parse_m3u_source(rank, name, text)
        print(f"[INFO] Fuente {name}: {len(parsed)} entradas, {len(epgs)} guías EPG.")
        all_entries.extend(parsed)
        all_epg.extend(epgs)
    return all_entries, all_epg
LOGO_EXT_TYPO_RE = re.compile(r"(?i)(\.(?:jpg|jpeg|png|webp|gif|svg))\1+(?=$|[?#])")
GITHUB_BLOB_RE = re.compile(
    r"^https?://github\.com/([^/]+)/([^/]+)/blob/([^/]+)/(.+)$",
    re.IGNORECASE,
)
IMAGE_MAGIC_BYTES: Tuple[bytes, ...] = (
    b"\x89PNG\r\n\x1a\n",
    b"\xff\xd8\xff",
    b"GIF87a",
    b"GIF89a",
)


def sanitize_logo_url(raw_logo: str) -> str:
    url = html.unescape(raw_logo or "").strip().strip("\"'")
    url = INVISIBLE_CHARS_RE.sub("", url)
    if not url:
        return ""
    if url.startswith("//"):
        url = "https:" + url
    elif not url.startswith(("http://", "https://")):
        if "." in url.split("/", 1)[0] and " " not in url:
            url = "https://" + url.lstrip("/")
        else:
            return ""
    url = re.sub(r"(?i)\.jpgg(?=$|[?#])", ".jpg", url)
    url = re.sub(r"(?i)\.pngg(?=$|[?#])", ".png", url)
    url = LOGO_EXT_TYPO_RE.sub(r"\1", url)
    blob_match = GITHUB_BLOB_RE.match(url)
    if blob_match:
        user, repo, branch, path = blob_match.groups()
        url = f"https://raw.githubusercontent.com/{user}/{repo}/{branch}/{path}"
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]
    return url


def is_valid_image_bytes(sample: bytes, content_type: str) -> bool:
    if not sample or len(sample) < 32:
        return False
    ctype = (content_type or "").lower()
    if "text/html" in ctype:
        return False
    head = sample.lstrip()
    if head[:15].lower().startswith((b"<!doctype", b"<html", b"<head", b"<body")):
        return False
    if any(sample.startswith(sig) for sig in IMAGE_MAGIC_BYTES):
        return True
    if sample[:4] == b"RIFF" and sample[8:12] == b"WEBP":
        return True
    if b"<svg" in head[:256].lower():
        return True
    return ctype.startswith("image/")


def load_json_cache(path: Path) -> Dict[str, dict]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_json_cache(path: Path, data: Dict[str, dict]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
    except Exception as exc:
        print(f"[WARN] No se pudo guardar caché {path}: {exc}")


def validate_logo_url(url: str, cache: Dict[str, dict], lock: threading.Lock) -> bool:
    clean = sanitize_logo_url(url)
    if not clean:
        return False
    now_ts = int(time.time())
    with lock:
        cached = cache.get(clean)
        if cached and now_ts - int(cached.get("ts", 0)) < 86400 * 3:
            return bool(cached.get("ok", False))
    ok = False
    for method in ("GET", "HEAD"):
        headers = {"User-Agent": USER_AGENT, "Accept": "image/*,*/*;q=0.8"}
        if method == "GET":
            headers["Range"] = "bytes=0-1023"
        req = urllib.request.Request(clean, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10, context=SSL_CTX) as resp:
                status = getattr(resp, "status", 200)
                ctype = resp.headers.get("Content-Type", "")
                if 200 <= status < 400:
                    if method == "GET":
                        sample = resp.read(1024)
                        ok = is_valid_image_bytes(sample, ctype)
                    else:
                        ok = ctype.lower().startswith("image/")
                    if ok:
                        break
        except urllib.error.HTTPError as err:
            if err.code in (403, 405, 429) and method == "GET":
                continue
        except Exception:
            continue
    with lock:
        cache[clean] = {"ok": ok, "ts": now_ts}
    return ok

MANUAL_LOGO_OVERRIDES: Dict[Tuple[str, str], str] = {}


def logo_format_priority(url: str) -> int:
    low = (url or "").lower().split("?", 1)[0]
    if low.endswith(".png"):
        return 0
    if low.endswith(".webp"):
        return 1
    if low.endswith((".jpg", ".jpeg")):
        return 2
    if low.endswith(".svg"):
        return 3
    return 4


def base_tvg_id(tvg_id: str) -> str:
    return normalize_nfc(tvg_id).split("@", 1)[0].strip().lower()


def resolve_and_propagate_logos(entries: Sequence[ChannelEntry]) -> None:
    cache = load_json_cache(LOGO_CACHE_FILE)
    lock = threading.Lock()
    unique_logos: Set[str] = set()
    for entry in entries:
        cleaned = sanitize_logo_url(entry.tvg_logo)
        entry.tvg_logo = cleaned
        if cleaned:
            unique_logos.add(cleaned)
    for override_url in MANUAL_LOGO_OVERRIDES.values():
        cleaned = sanitize_logo_url(override_url)
        if cleaned:
            unique_logos.add(cleaned)

    valid_map: Dict[str, bool] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        futures = {
            pool.submit(validate_logo_url, u, cache, lock): u
            for u in sorted(unique_logos)
        }
        for fut in concurrent.futures.as_completed(futures):
            u = futures[fut]
            try:
                valid_map[u] = bool(fut.result())
            except Exception:
                valid_map[u] = False
    save_json_cache(LOGO_CACHE_FILE, cache)

    by_full_id: Dict[str, List[Tuple[int, int, str]]] = {}
    by_base_id_country: Dict[Tuple[str, str], List[Tuple[int, int, str]]] = {}
    by_country_scope_name: Dict[Tuple[str, str, str], List[Tuple[int, int, str]]] = {}

    for entry in entries:
        if entry.tvg_logo and not valid_map.get(entry.tvg_logo, False):
            entry.tvg_logo = ""
        if not entry.tvg_logo:
            continue
        src_prio = 0 if entry.source_name in ("iptv-org-spa", "tdtchannels") else entry.source_rank
        fmt_prio = logo_format_priority(entry.tvg_logo)
        score = (src_prio, fmt_prio, entry.tvg_logo)
        if entry.tvg_id:
            by_full_id.setdefault(entry.tvg_id.lower(), []).append(score)
            bid = base_tvg_id(entry.tvg_id)
            if bid and entry.country_iso:
                by_base_id_country.setdefault((bid, entry.country_iso), []).append(score)
        folded = fold_ascii(entry.clean_name)
        if folded and entry.country_iso:
            by_country_scope_name.setdefault(
                (entry.country_iso, entry.scope_tag, folded), []
            ).append(score)

    recovered = 0
    for entry in entries:
        folded = fold_ascii(entry.clean_name)
        override = MANUAL_LOGO_OVERRIDES.get((entry.country_iso, folded), "")
        if override:
            clean_ov = sanitize_logo_url(override)
            if clean_ov and valid_map.get(clean_ov, False):
                entry.tvg_logo = clean_ov
                continue
        if entry.tvg_logo:
            continue
        candidates: List[Tuple[int, int, str]] = []
        if entry.tvg_id and entry.tvg_id.lower() in by_full_id:
            candidates.extend(by_full_id[entry.tvg_id.lower()])
        elif entry.tvg_id and entry.country_iso:
            bid = base_tvg_id(entry.tvg_id)
            if (bid, entry.country_iso) in by_base_id_country:
                candidates.extend(by_base_id_country[(bid, entry.country_iso)])
        if not candidates and folded and entry.country_iso:
            key = (entry.country_iso, entry.scope_tag, folded)
            if key in by_country_scope_name:
                candidates.extend(by_country_scope_name[key])
        if candidates:
            candidates.sort()
            entry.tvg_logo = candidates[0][2]
            recovered += 1
    print(f"[INFO] Logos validados: {sum(1 for v in valid_map.values() if v)}/{len(valid_map)}; recuperados por propagación: {recovered}.")
LANGUAGE_CODES: Set[str] = {"EN", "ES", "FR", "PT", "DE", "IT", "AR", "NL", "PL", "RO"}

COUNTRY_NAME_TO_ISO: Dict[str, str] = {
    "ecuador": "EC",
    "argentina": "AR",
    "bolivia": "BO",
    "brasil": "BR",
    "brazil": "BR",
    "chile": "CL",
    "colombia": "CO",
    "espana": "ES",
    "spain": "ES",
    "mexico": "MX",
    "paraguay": "PY",
    "peru": "PE",
    "uruguay": "UY",
    "venezuela": "VE",
    "costa rica": "CR",
    "el salvador": "SV",
    "guatemala": "GT",
    "honduras": "HN",
    "nicaragua": "NI",
    "panama": "PA",
    "puerto rico": "PR",
    "republica dominicana": "DO",
    "rep dominicana": "DO",
    "rep. dominicana": "DO",
    "dominican republic": "DO",
    "cuba": "CU",
    "aruba": "AW",
    "belice": "BZ",
    "belize": "BZ",
    "curazao": "CW",
    "curacao": "CW",
    "sint maarten": "SX",
    "estados unidos": "US",
    "ee.uu.": "US",
    "eeuu": "US",
    "usa": "US",
    "united states": "US",
    "canada": "CA",
    "andorra": "AD",
    "guinea ecuatorial": "GQ",
    "equatorial guinea": "GQ",
    "alemania": "DE",
    "germany": "DE",
    "francia": "FR",
    "france": "FR",
    "italia": "IT",
    "italy": "IT",
    "reino unido": "GB",
    "portugal": "PT",
    "paises bajos": "NL",
    "polonia": "PL",
    "rumania": "RO",
    "rumania": "RO",
    "rusia": "RU",
    "turquia": "TR",
    "china": "CN",
    "japon": "JP",
    "corea del sur": "KR",
    "india": "IN",
    "iran": "IR",
    "australia": "AU",
    "nueva zelanda": "NZ",
}

ES_TERRITORIES: Tuple[str, ...] = (
    "andalucia", "aragon", "asturias", "cantabria", "castilla-la mancha",
    "castilla y leon", "cataluna", "catalunya", "c. de madrid", "madrid",
    "c. foral de navarra", "navarra", "c. valenciana", "valencia", "alicante",
    "castellon", "extremadura", "galicia", "illes balears", "mallorca",
    "la rioja", "melilla", "pais vasco", "r. de murcia", "murcia", "canarias",
    "tenerife", "lanzarote", "fuerteventura", "malaga", "cadiz", "sevilla",
    "cordoba", "granada", "jaen", "huelva", "almeria", "vizcaya", "bizkaia",
)

SINGLE_COUNTRY_GROUP_MAP: Dict[str, str] = {
    "EC": "Ecuador",
    "AR": "Argentina",
    "BO": "Bolivia",
    "BR": "Brasil",
    "CL": "Chile",
    "CO": "Colombia",
    "ES": "España Nacionales",
    "MX": "México",
    "PY": "Paraguay",
    "PE": "Perú",
    "UY": "Uruguay",
    "VE": "Venezuela",
    "CR": "Costa Rica",
    "SV": "El Salvador",
    "GT": "Guatemala",
    "HN": "Honduras",
    "NI": "Nicaragua",
    "PA": "Panamá",
    "PR": "Puerto Rico",
    "DO": "República Dominicana",
    "CU": "Cuba",
    "US": "Estados Unidos",
    "CA": "Canadá",
}
TDT_NON_ES_GROUPS: Tuple[str, ...] = (
    "int. europa", "int. america", "int. asia", "int. africa",
    "int. otros", "deportivos int.", "musicales",
)

def extract_iso_from_tvg_id(tvg_id: str, source_name: str, raw_group: str) -> str:
    base = base_tvg_id(tvg_id)
    if "." not in base:
        return ""
    suffix = base.rsplit(".", 1)[-1].strip().lower()
    if suffix == "dr":
        return "DO"
    if suffix == "uk":
        return "GB"
    if suffix == "tv":
        grp_fold = fold_ascii(raw_group)
        if source_name == "tdtchannels" and not any(g in grp_fold for g in TDT_NON_ES_GROUPS):
            return "ES"
        return ""
    if len(suffix) == 2 and suffix.isalpha():
        return suffix.upper()
    return ""

def detect_language_code(raw_title: str) -> str:
    m = re.search(
        r"(?:\[\s*(EN|ES|FR|PT|DE|IT|AR|NL|PL|RO)\s*\]|\(\s*(EN|ES|FR|PT|DE|IT|AR|NL|PL|RO)\s*\)|\s+(EN|FR|PT|DE|IT|AR|NL|PL|RO)$)",
        raw_title or "",
    )
    if m:
        code = next(g for g in m.groups() if g)
        if code in LANGUAGE_CODES:
            return code
    return ""

def detect_scope_tag(raw_title: str, clean_name: str, raw_group: str) -> str:
    title_fold = fold_ascii(raw_title)
    name_fold = fold_ascii(clean_name)
    grp_fold = fold_ascii(raw_group)
    if re.search(r"\b(?:radio|fm|am|emisora|estacion|estereo|stereo|rne)\b", name_fold):
        return "Rad"
    if re.search(r"\b(?:internacional|international|europa|asia|america|world|global|int\.)\b", title_fold):
        return "Int"
    if re.search(r"\b(?:regional|autonomic\w*|forta)\b", title_fold) or "forta" in grp_fold:
        return "Reg"
    if re.search(r"\b(?:provincial|departamental|estatal|estadual|repetidoras)\b", title_fold) or "repetidoras" in grp_fold:
        return "Prov"
    if re.search(r"\b(?:local|municipal|cantonal|comunal|distrital|demarcacion|locales)\b", title_fold) or "locales" in grp_fold:
        return "Loc"
    if "(" in (raw_title or "") and not re.search(r"\(\s*(?:nacional|internacional|hd|sd|fhd|opc\.?\s*\d+)\s*\)", title_fold):
        return "Loc"
    return "Nac"

def detect_origin_and_scope(entry: ChannelEntry) -> None:
    title_fold = fold_ascii(entry.raw_title)
    grp_fold = fold_ascii(entry.raw_group)
    entry.lang_code = detect_language_code(entry.raw_title)
    iso = ""
    for cname, code in sorted(COUNTRY_NAME_TO_ISO.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"(?<![a-z0-9]){re.escape(cname)}(?![a-z0-9])", title_fold):
            iso = code
            break
    if not iso and entry.tvg_id:
        iso = extract_iso_from_tvg_id(entry.tvg_id, entry.source_name, entry.raw_group)
    if not iso:
        for cname, code in sorted(COUNTRY_NAME_TO_ISO.items(), key=lambda kv: -len(kv[0])):
            if re.search(rf"(?<![a-z0-9]){re.escape(cname)}(?![a-z0-9])", grp_fold):
                iso = code
                break
    if not iso and any(re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", grp_fold) for t in ES_TERRITORIES):
        iso = "ES"
    if iso == "TV" and entry.source_name == "tdtchannels":
        iso = "ES"
    entry.country_iso = iso
    entry.scope_tag = detect_scope_tag(entry.raw_title, entry.clean_name, entry.raw_group)
NATIONAL_CORP_RULES: List[Tuple[str, str, str]] = [
    ("Guatemala TV Chichicasteca", r"(?i)\b(?:television\s+chichicasteca|tv\s+chichicasteca)\b", ""),
    ("México Televisa", r"(?i)\b(?:las\s+estrellas|canal\s+5\b.*\b(?:mx|mexico|xet)|nu9ve|golden(?:\s+edge|\s+premier(?:\s*2)?|\s+plus|\.sv|\.cr)?|de\s*pel[ií]cula(?:\s+plus|\s+us|\.sv)?|tlnovelas(?:\.sv)?|univision\s+tlnovelas|distrito\s*comedia(?:\.gt)?|unicable(?:\.mx)?|telehit(?:\s+musica)?|bandamax|bitme(?:\.ni)?)\b", ""),
    ("México Azteca", r"(?i)\b(?:azteca\s+(?:uno|7|cinema|internacional|deportes\s+network)|adn\s*40|a\+\s*guate|azcorazon(?:\.sv)?|azmundo|clic\s+tv)\b", ""),
    ("México Imagen", r"(?i)\b(?:imagen\s+televisi[oó]n|imagen\s+radio|exc[eé]lsior\s+tv)\b", "MX"),
    ("México Multimedios", r"(?i)\b(?:multimedios|milenio\s+televisi[oó]n)\b", "MX"),
    ("México SPR / Públicos", r"(?i)\b(?:canal\s+catorce|canal\s+once|once\s+ni[ñn]as|tv\s+unam|capital\s+21|mx\s+nuestro\s+cine|altavoz\s+radio)\b", "MX"),
    ("Argentina América", r"(?i)\b(?:am[eé]rica\s+2|a24|am[eé]rica\s+sports|la\s+red\s+am\s+910)\b", "AR"),
    ("Argentina Clarín / Artear", r"(?i)\b(?:el\s+trece|eltrecetv|ciudad\s+magazine|volver|quiero\s+m[uú]sica|canal\s+rural|tyc\s+sports|9link\s+chaco|canal\s+9\s+link|canal\s+9\s+resistencia|canal\s+10\s+mar\s+del\s+plata)\b", "AR"),
    ("Argentina Pramer / Claxson", r"(?i)\b(?:i\.?sat|muchmusic|\bhtv\b)\b", ""),
    ("Argentina Telefe", r"(?i)\b(?:telefe|el\s+ocho\s+tucum[aá]n|canal\s+11\s+salta|canal\s+2\s+misiones|canal\s+7\s+neuqu[eé]n|canal\s+9\s+tele\s*vida\s+mendoza)\b", "AR"),
    ("Bolivia Red ADVenir", r"(?i)\bred\s+advenir\b", "BO"),
    ("Brasil Globo", r"(?i)\b(?:tv\s+globo|globonews|sportv|multishow|\bgnt\b|canal\s+brasil)\b", "BR"),
    ("Brasil Nuevo Tiempo", r"(?i)\b(?:red\s+advenir|nuevo\s+tiempo|novo\s+tempo)\b", ""),
    ("Brasil Record", r"(?i)\b(?:recordtv|record\s+(?:internacional|news))\b", "BR"),
    ("Brasil SBT", r"(?i)\bsbt\b", "BR"),
    ("Chile CHV / Vytal Group", r"(?i)\b(?:chilevisi[oó]n|\bchv\b)\b", "CL"),
    ("Chile Megamedia", r"(?i)\b(?:mega\s*(?:2|ficci[oó]n|plus)|meganoticias|etc\s+tv)\b", "CL"),
    ("Chile Multimedios", r"(?i)\b(?:13\s*go|13go|13\s+realidades|13\s+pop|13\s+teleseries|13\s+humor|13\s+kids|13\s+festival|13c|13t|13\s+entretenci[oó]n|t13|deportes13)\b", "CL"),
    ("Chile TVN", r"(?i)\b(?:tvn\s*2?|tvn3|24\s+horas\s*\(?chile\)?|tv\s+chile|\bntv\b)\b", "CL"),
    ("Colombia OAL", r"(?i)\b(?:canal\s+rcn|rcn\s*2|rcn\s+hd2|rcn\s+m[aá]s|rcn\s+novelas|noticias\s+rcn|nuestra\s+tele|ntn24|win\s+sports|win\+)\b", "CO"),
    ("Colombia Valorem", r"(?i)\b(?:caracol|blu\s+radio|la\s+kalle)\b", "CO"),
    ("España Atresmedia", r"(?i)\b(?:antena\s+3|la\s*sexta|atreseries|a3cine|atrescine|atresplayer|onda\s+cero|europa\s+fm|¡?hola!?\s*(?:tv|play))\b", ""),
    ("España COPE / TRECE", r"(?i)\b(?:cadena\s+100|rockfm|megastar\s+fm)\b", "ES"),
    ("España Love TV", r"(?i)\blove\s+(?:nature|wine|the\s+planet|travel|pets|stories)\b", ""),
    ("España Mediaset", r"(?i)\b(?:cuatro|\bfdf\b|factor[ií]a\s+de\s+ficci[oó]n|divinity|be\s+mad|boing|mitele)\b", "ES"),
    ("España Movistar+", r"(?i)\b(?:movistar\s+(?:laliga|liga\s+de\s+campeones|estrenos|cine|series|documentales)|#vamos)\b", "ES"),
    ("España Prisa / LOS40", r"(?i)\b(?:los\s*40|cadena\s+dial|cadena\s+ser|radiol[eé]|w\s+radio)\b", ""),
    ("España RTVE", r"(?i)\b(?:la\s+1\b|la\s+2\b|la\s+2cat|canal\s+24\s+horas\s+rtve|\+24|teledeporte|\btdp\b|\+tdp|clan\b|tve\s+internacional|star\s+tve|tve\s+star|rne\b|r[aà]dio\s+4|rtve)\b", "ES"),
    ("España Squirrel / BOM", r"(?i)\b(?:bom\s+(?:cine|channel)|squirrel(?:\s+2|\s+cine|\s+series)?)\b", "ES"),
    ("España FORTA / Autonómicas", r"(?i)\b(?:tv3cat|tv3\b|3/24|\b324\b|esport3|super3|\bsx3\b|canal\s+sur|andaluc[ií]a\s+tv|telemadrid|la\s+otra|etb\s*[1-4]|etb\s+basque|tvg\s*2?|à\s+punt|castilla-la\s+mancha\s+media|arag[oó]n\s+tv|\btpa\s*[78]?\b|ib3|canal\s+extremadura|7rm|televisi[oó]n\s+canaria)\b", "ES"),
    ("Perú ATV", r"(?i)\b(?:atv\+|atv\s+sur|atv\s+noticias|la\s+tele)\b", "PE"),
    ("Perú América", r"(?i)\b(?:am[eé]rica\s+noticias|canal\s+n)\b", "PE"),
    ("Venezuela Cisneros", r"(?i)\bve\s+plus\b", ""),
    ("Venezuela Venevisión", r"(?i)\bvenevisi[oó]n\b", ""),
    ("Costa Rica Repretel", r"(?i)\brepretel\b", "CR"),
    ("Costa Rica Teletica", r"(?i)\b(?:teletica|td\+\s*2?)\b", "CR"),
    ("El Salvador Megavisión", r"(?i)\b(?:megavisi[oó]n\s+canal\s+(?:19|21)|canal\s+(?:19|21)\s+megavisi[oó]n|\bgmv\b)\b", "SV"),
    ("El Salvador RSM / TCS", r"(?i)\b(?:canal\s+(?:2|4|6)\s+tcs|tcs\+|tcs\s+go|canal\s+12\s+rsm|canal\s+11\s+tutv|\btutv\b)\b", "SV"),
    ("República Dominicana Telemicro", r"(?i)\b(?:telemicro|digital\s+15|primera\s+fm|independencia\s+fm)\b", "DO"),
    ("República Dominicana Telenord", r"(?i)\btelenord\b", "DO"),
]
GLOBAL_BRAND_RULES: List[Tuple[str, str]] = [
    ("HBO / Cinemax", r"(?i)\b(?:hbo\s*(?:1|2|plus|\+|pop|family|xtreme|mundi|signature|comedy|zone|latino|latin)?|cinemax|moremax|actionmax|thrillermax|moviemax|5starmax|outermax)\b"),
    ("Universal", r"(?i)\b(?:studio\s+universal|universal\s+(?:tv|channel|cinema|comedy|crime|premiere|reality)|dreamworks|dreamswork)\b"),
    ("Warner Bros.", r"(?i)\b(?:adult\s+swim|boomerang|cartoon\s+network|cartoonito|\bspace\b|\btbs\b|\btcm\b|tnt(?:\s+(?:novelas|series|sports))?|tooncast|warner\s+(?:channel|tv)|trutv)\b"),
    ("A&E Networks", r"(?i)\b(?:a&e|history(?:\s+(?:channel|2|latin))?|\bh2\b|lifetime(?:\s+movies)?|\blmn\b|crime\s*(?:&|\+)\s*investigation|vice\s+tv)\b"),
    ("AMC Networks", r"(?i)\b(?:amc(?:\+|series|\s+en|\s+latin|\s+crime|\s+break)?|europa\s+europa|film\s*(?:&|and)\s*arts|sundance(?:\s*tv)?|el\s*gourmet|canal\s+hollywood|\bodisea\b|canal\s+cocina|\bdecasa\b|\bselekt\b|bbc\s+america)\b"),
    ("Sony Pictures", r"(?i)\b(?:sony\s+(?:channel|entertainment|movies|canal|one)|cine\s+sony|\baxn\b)\b"),
    ("NBC Universal", r"(?i)\b(?:usa\s+network|(?<!\w)e!(?!\w)|syfy|sci\s+fi|\bcnbc\b|\bmsnbc\b|oxygen|golf\s+channel|peacock|nbc\s+universo)\b"),
    ("Paramount Global", r"(?i)\b(?:mtv\b|nickelodeon|\bnick\s*(?:jr\.?|music|toons)?\b|comedy\s+central|paramount\s+(?:network|channel)|\bcbs\b|smithsonian\s+channel|showtime|bet\s+her|tv\s+land)\b"),
    ("The Walt Disney Company", r"(?i)\b(?:disney\s*(?:channel|jr\.?|junior|xd|cinemagic)|cinecanal|star\s+(?:channel|life|action|cinema|classics|comedy|fun|hits|series)|\bfxm\b|nat\s+geo|national\s+geographic|baby\s*tv|freeform)\b"),
    ("Discovery", r"(?i)\b(?:animal\s+planet|discovery(?:\s+(?:channel|home|h&h|id|kids|science|theater|turbo|world|familia|en\s+espa[ñn]ol))?|investigation\s+discovery|\bdmax\b|\bhgtv\b|\btlc\b|food\s+network|travel\s+channel|magnolia\s+network|motortrend|science\s+channel|cooking\s+channel|eurosport)\b"),
    ("Telemundo", r"(?i)\b(?:telemundo|nbc\s+universo)\b"),
    ("Univision", r"(?i)\b(?:univision|unim[aá]s|\btudn\b|galavisi[oó]n)\b"),
    ("Estrella Media", r"(?i)\b(?:cine\s+estrella|estrella\s+(?:games|tv|news))\b"),
    ("Albavisión", r"(?i)\balbavisi[oó]n\b"),
    ("Starz", r"(?i)\b(?:starz(?:\s+encore)?|lionsgate\+|starzplay)\b"),
    ("BBC", r"(?i)\b(?:bbc\s+(?:one|two|three|four|news|world|earth|first|brit|lifestyle|drama|series|history|food|kids)|cbeebies|\bcbbc\b)\b"),
    ("ENT", r"(?i)\bent\s+(?:channel|family|extreme|comedy|movies|m[oó]vies|drama|classic|classics|life|action|kids)\b"),
    ("FMH", r"(?i)\bfmh\s+(?:farwest|rewind|flashback|movies|family|atlas|kids|kizzy|kizzi|action|drama|music)\b"),
    ("MXC / Max tv", r"(?i)\b(?:maxc(?:\s+(?:tv|family|comedy|kids))?|maxcine|max2\s+tv|maxtv(?:\s+(?:movies|retro|action|series))?)\b"),
    ("Miami TV", r"(?i)\bmiami\s*tv\b"),
    ("ESPN / Fox Sports", r"(?i)\b(?:espn\s*[1-7+]?|espn\s+(?:extra|premium|deportes|news)|fox\s+sports|fox\s+deportes|\bfox\s+(?:bolivia|esa|hnd|cr|gua|nic|central)\b|livenow\s+from\s+fox|fox\s+(?:news|business|weather|soul))\b"),
    ("Claro Video / DGO", r"(?i)\b(?:canal\s+claro|claro\s+(?:cinema|m[uú]sica|sports|video)|dsports|directv\s+sports|\bdgo\b|ondirectv)\b"),
    ("Tigo Sports", r"(?i)\btigo\s+sports\b"),
    ("DAZN", r"(?i)\bdazn\b"),
    ("Sky", r"(?i)\bsky\s+sports\b"),
    ("Depor Global", r"(?i)\b(?:fifa\+|fifa\s+plus|\bufc\b|glory\s+kickboxing|pfl\s+mma|hard\s+knocks\s+mma|bellator|one\s+championship|world\s+poker\s+tour|red\s*bull\s+tv|olympic\s+channel|rally\s+tv|bein\s+sports|fuel\s+tv|motorvision|mtrspt1|racer\s+international|mavtv|tennis\s+(?:channel|\+)|women'?s\s+sports\s+network|world\s+billiards\s+tv|lucha\s+plus)\b"),
    ("MediaPro / Gol", r"(?i)\b(?:gol\s+(?:play|mundial|classics|stadium)|ubeat)\b"),
    ("Noticias Internacionales", r"(?i)\b(?:cnn\b|\bhln\b|euronews|\bdw\b|france\s+24|\brt\s+(?:noticias|en\s+espa[ñn]ol|documentary)\b|cgtn|al\s+jazeera|bloomberg|sky\s+news|gb\s+news|tv\s+brics|newsmax|hispantv|nhk\s+world|arirang\s+tv|trt\s+(?:world|haber|espa[ñn]ol)|channel\s+newsasia|current\s+time\s+tv|abc\s+news|india\s+today|aaj\s+tak|ndtv|new\s+delhi\s+tv|republic\s+world\s+tv|news\s+of\s+the\s+world)\b"),
    ("Redes Religiosas", r"(?i)\b(?:3abn|bethel(?:\s+tv)?|\bejtv\b|enlace(?:\s+(?:tv|juvenil|tbn))?|ewtn|tv\s+man[aá]|man[aá]\s+iglesia)\b"),
    ("Acontra+ / FlixOlé", r"(?i)\b(?:acontra\+|acontra\s+plus|flixol[eé])\b"),
    ("Amazon / Apple TV+", r"(?i)\b(?:prime\s+video|amazon\s+freevee|apple\s+tv\+?)\b"),
    ("Canela.TV / FreeTV", r"(?i)\b(?:canela(?:\.tv|\s+tv|\s+cine|\s+acci[oó]n|\s+peli|\s+seasonal|\s+narco|\s+cl[aá]sicos|\s+pasi[oó]n|\s+secretos|\s+deportes|\s+kids|\s+music)?|novel[ií]sima|freetv|mi\s+raza\s+canal|mi\s+miedo\s+canal|gritos\s+tv)\b"),
    ("Crunchyroll / YouTube TV", r"(?i)\b(?:crunchyroll|youtube\s+tv)\b"),
    ("DistroTV / Plex", r"(?i)\b(?:distrotv|\bplex\b)\b"),
    ("LG / Samsung", r"(?i)\b(?:lg\s+1(?:\+1|:\s*films|:\s*spotlight)?|lg\s+channels|samsung\s+tv\s+plus)\b"),
    ("Mercado Play", r"(?i)\bmercado\s+play\b"),
    ("Mitele FAST", r"(?i)\bmitele\s+fast\b"),
    ("Paramount+", r"(?i)\bparamount(?:\+|\s+plus)\b"),
    ("Pluto TV", r"(?i)\bpluto\s+tv\b"),
    ("Rakuten / Run:time", r"(?i)\b(?:rakuten(?:\s+(?:tv|viki))?|run\s*:\s*time|runtime)\b"),
    ("Redes FAST", r"(?i)\b(?:energy\s*tv|filmrise|memorias\s+(?:tv|del\s+coraz[oó]n)|stingray|totalmusic|trace\s+(?:africa|brazuca|gospel|latina|mziki|naija|sport|urban|vanilla)|vevo|xphere|xtrema)\b"),
    ("Rlaxx TV / Xiaomi TV+", r"(?i)\b(?:rlaxx\s+tv|xiaomi\s+tv\+)\b"),
    ("Roku / Xumo", r"(?i)\b(?:roku\s+channel|\bxumo\b)\b"),
    ("RTVE Play / Atresplayer FAST", r"(?i)\b(?:rtve\s+play|atresplayer\s+fast)\b"),
    ("Tivify / Agile TV FAST", r"(?i)\b(?:tivify|agile\s+tv)\b"),
    ("Tubi / ViX", r"(?i)\b(?:tubi(?:\s+tv)?|vix\+?)\b"),
]
ARUBA_BELICE_ISOS: Set[str] = {"AW", "BZ"}
CURAZAO_SXM_ISOS: Set[str] = {"CW", "SX"}
CARIBE_CEAM_ISOS: Set[str] = {
    "AG", "AI", "BB", "BL", "BQ", "BS", "DM", "GD", "GP", "HT", "JM",
    "KN", "KY", "LC", "MF", "MQ", "MS", "TC", "TT", "VC", "VG", "VI",
}
EUROPA_ISOS: Set[str] = {
    "AD", "AL", "AM", "AT", "AZ", "BA", "BE", "BG", "BY", "CH", "CY",
    "CZ", "DE", "DK", "EE", "FI", "FO", "FR", "GB", "UK", "GE", "GI",
    "GR", "HR", "HU", "IE", "IS", "IT", "LI", "LT", "LU", "LV", "MC",
    "MD", "ME", "MK", "MT", "NL", "NO", "PL", "PT", "RO", "RS", "RU",
    "SE", "SI", "SK", "SM", "UA", "VA", "XK",
}
ASIA_ISOS: Set[str] = {
    "AE", "AF", "BD", "BH", "BN", "BT", "CN", "HK", "ID", "IL", "IN",
    "IQ", "IR", "JO", "JP", "KG", "KH", "KP", "KR", "KW", "KZ", "LA",
    "LB", "LK", "MM", "MN", "MO", "MV", "MY", "NP", "OM", "PH", "PK",
    "PS", "QA", "SA", "SG", "SY", "TH", "TJ", "TL", "TM", "TR", "TW",
    "UZ", "VN", "YE",
}
AFRICA_ISOS: Set[str] = {
    "AO", "BF", "BI", "BJ", "BW", "CD", "CF", "CG", "CI", "CM", "CV",
    "DJ", "DZ", "EG", "EH", "ER", "ET", "GA", "GH", "GM", "GN", "GQ",
    "GW", "KE", "KM", "LR", "LS", "LY", "MA", "MG", "ML", "MR", "MU",
    "MW", "MZ", "NA", "NE", "NG", "RE", "RW", "SC", "SD", "SL", "SN",
    "SO", "SS", "ST", "SZ", "TD", "TG", "TN", "TZ", "UG", "YT", "ZA",
    "ZM", "ZW",
}
OCEANIA_ISOS: Set[str] = {
    "AS", "AU", "CK", "FJ", "FM", "GU", "KI", "MH", "MP", "NC", "NF",
    "NR", "NU", "NZ", "PF", "PG", "PW", "SB", "TK", "TO", "TV", "VU",
    "WF", "WS",
}

GENERAL_RULES: List[Tuple[str, str]] = [
    ("Anime y Animación", r"(?i)\b(?:anime|anim[eé]|manga|animaci[oó]n|animation|animax|otaku|hentai|donghua)\b"),
    ("Ciencia y Tecnología", r"(?i)\b(?:ciencia|science|tecnolog[ií]a|tech|technology|espacio|astronom[ií]a|cosmos|nasa|innovaci[oó]n|inform[aá]tica|cibern[eé]tica|sci-?fi)\b"),
    ("Clásicos y Cine Retro", r"(?i)\b(?:cine\s+cl[aá]sico|classic\s+movies|cine\s+de\s+oro|[eé]poca\s+de\s+oro|blanco\s+y\s+negro|black\s+and\s+white|vintage\s+cinema|golden\s+age|cine\s+antiguo|cine\s+del\s+recuerdo)\b"),
    ("Cine y Películas", r"(?i)\b(?:cine|cinema|pel[ií]culas|films?|movies?|estrenos|cartelera|taquilla|megaplex|blockbuster|s[eé]ptimo\s+arte|cineclub|terror|horror|suspenso|thriller)\b"),
    ("Cocina y Gastronomía", r"(?i)\b(?:cocina|cooking|cook|gastronom[ií]a|recetas|culinari[ao]|culinary|chef|food|comida|sabor|gourmet|reposter[ií]a|parrilla|panader[ií]a)\b"),
    ("Comedia y Humor", r"(?i)\b(?:comedia|comedy|humor|stand-?up|risas|chistes|parodia|s[aá]tira|sketches|sitcom|carcajadas|funny)\b"),
    ("Comunitarios y Universitarios", r"(?i)\b(?:comunitario|community|vecinal|barrio|ciudadano|universitari[ao]|universidad|campus|facultad|estudiantil)\b"),
    ("Cultura y Arte", r"(?i)\b(?:cultura|culture|cultural|arte|arts|teatro|[oó]pera|danza|ballet|literatura|libros|museos|patrimonio|folclore|folklore|bellas\s+artes)\b"),
    ("Cumbia, Salsa y Tropical", r"(?i)\b(?:cumbia|salsa|plancha|vallenato|tropical|merengue|bachata|guaracha|chicha|tex-?mex|norte[ñn]a|banda|ranchera|regional\s+mexicano|rumba|bailanta)\b"),
    ("Esports y Gaming", r"(?i)\b(?:e-?sports|gaming|gamer|videojuegos|video\s+games|consola|playstation|xbox|nintendo|arcade)\b"),
    ("Deportes", r"(?i)\b(?:deportes?|sports?|f[uú]tbol|football|soccer|b[aá]squet|baloncesto|basketball|tenis|tennis|boxeo|boxing|mma|lucha|wrestling|b[eé]isbol|baseball|voleibol|ciclismo|golf|atletismo|ol[ií]mpico)\b"),
    ("Documentales", r"(?i)\b(?:documentales?|documentary|docs|historia|history|biograf[ií]as?|biography|investigaci[oó]n|cr[oó]nicas|enigmas|misterios|civilizaciones)\b"),
    ("Educación", r"(?i)\b(?:educaci[oó]n|educativo|education|ense[ñn]anza|aprender|aprendizaje|escuela|colegio|aula|academia|idiomas|cursos|tutoriales|capacitaci[oó]n|did[aá]ctico)\b"),
    ("Infantil y Juvenil", r"(?i)\b(?:infantil|ni[ñn]os|ni[ñn]as|kids?|cartoons?|caricaturas|dibujos\s+animados|juvenil|teens?|junior|peques|peque[ñn]ines|cuentos|preescolar|baby|beb[eé]s|family)\b"),
    ("Institucionales y Parlamentos", r"(?i)\b(?:institucional|congreso|senado|asamblea|parlamento|diputado|justicia|judicial|corte|tribunal|gobierno|legislativo|municipio|alcald[ií]a|prefectura|ministerio)\b"),
    ("Motor y Automovilismo", r"(?i)\b(?:motors?|automovilismo|autos|carros|coches|automotriz|motociclismo|motos|rally|f1|f[oó]rmula|nascar|karting|tuning|mec[aá]nica|velocidad|speed|carreras|racing|4x4|off-?road)\b"),
    ("Música", r"(?i)\b(?:m[uú]sica|music|musical|hits|[eé]xitos|pop|rock|jazz|cl[aá]sica|classical|blues|metal|punk|indie|electr[oó]nica|techno|house|reggaet[oó]n|urbano|hip-?hop|rap|folk|country|karaoke|conciertos|videoclips|sky\s+folk)\b"),
    ("Naturaleza y Vida Silvestre", r"(?i)\b(?:naturaleza|nature|vida\s+silvestre|wildlife|fauna|flora|animales|mascotas|pets|ecolog[ií]a|medio\s+ambiente|planeta|earth|oc[eé]ano|selva|bosque|conservaci[oó]n)\b"),
    ("Noticias", r"(?i)\b(?:noticias|news|informativos?|actualidad|noticiero|prensa|periodismo|diario|reporte|[uú]ltima\s+hora|breaking|econom[ií]a|finanzas|negocios|business)\b"),
    ("Publicidad y Compras", r"(?i)\b(?:publicidad|compras|shopping|shop|televenta|teleshopping|ventas|ofertas|promociones|tienda|store|bazar|cat[aá]logo|infomercial)\b"),
    ("Religión y Espiritualidad", r"(?i)\b(?:religi[oó]n|religioso|cristian[ao]|cat[oó]lic[ao]|evang[eé]lic[ao]|adventista|pentecostal|\bfe\b|espiritualidad|dios|jes[uú]s|cristo|biblia|iglesia|parroquia|misa|culto|oraci[oó]n|bendici[oó]n|gospel|esperanza)\b"),
    ("Retro", r"(?i)\b(?:retro|nostalgia|nost[aá]lgico|recuerdos?|vintage|anta[ñn]o|70s|80s|90s|2000s|oldies|archivo\s+tv|televisi[oó]n\s+del\s+recuerdo)\b"),
    ("Salud y Bienestar", r"(?i)\b(?:salud|health|bienestar|wellness|medicina|m[eé]dico|doctor|cl[ií]nica|hospital|prevenci[oó]n|nutrici[oó]n|dieta|fitness|ejercicio|gimnasio|gym|yoga|pilates|meditaci[oó]n|vida\s+sana)\b"),
    ("Telenovelas", r"(?i)\b(?:telenovelas?|novelas?|melodrama|pasi[oó]n|coraz[oó]n|romance|culebr[oó]n)\b"),
    ("Series", r"(?i)\b(?:series?|ficci[oó]n|dramas?|k-?drama|doramas?|c-?drama|crimen|policiaco|temporadas|episodios|marat[oó]n)\b"),
    ("Viajes y Turismo", r"(?i)\b(?:viajes|travel|turismo|tur[ií]stico|destinos|aventura|adventure|expedici[oó]n|explorar|explorador|mochila|mochilero|hoteles|rutas|gu[ií]a\s+tur[ií]stica|vacaciones)\b"),
    ("Entretenimiento y Variedades", r"(?i)\b(?:entretenimiento|entertainment|variedades|variety|magaz[ií]n|magazine|espect[aá]culos|far[aá]ndula|shows?|revista|chismes|celebridades|lifestyle|estilo\s+de\s+vida|hogar)\b"),
    ("Locales y Regionales", r"(?i)\b(?:local|regional|provincial|departamental|cantonal|municipal|teledifusora)\b"),
    ("Radio", r"(?i)\b(?:radio|\bfm\b|\bam\b|emisora|estaci[oó]n|frecuencia|est[eé]reo|stereo|radiodifusora)\b"),
]
PARAMOUNT_PLUTO_RE = re.compile(
    r"(?i)\b(?:mtv|nickelodeon|\bnick\b|comedy\s+central|smithsonian\s+channel)\b"
)

def classify_channel(entry: ChannelEntry) -> None:
    text = f"{entry.clean_name} {entry.raw_title} {entry.tvg_id}"
    iso = entry.country_iso
    url_low = (entry.url or "").lower()
    grp_fold = fold_ascii(entry.raw_group)

    if iso == "AR" and re.search(r"(?i)\bcanal\s+22\b", entry.raw_title):
        entry.target_group = "Argentina"
        return
    if iso == "AR" and re.search(r"(?i)\btelecinco\b", entry.clean_name):
        entry.target_group = "Argentina"
        return
    if iso == "PE" and re.search(r"(?i)\bmovistar\s+(?:deportes|plus)\b", entry.clean_name):
        entry.target_group = "Perú"
        return
    if re.search(r"(?i)\btrece\b", entry.clean_name):
        if iso == "ES":
            entry.target_group = "España COPE / TRECE"
            return
        if iso in ("CO", "PY"):
            entry.target_group = SINGLE_COUNTRY_GROUP_MAP[iso]
            return

    for grp_name, pattern, req_iso in NATIONAL_CORP_RULES:
        if req_iso and iso != req_iso:
            continue
        if re.search(pattern, text):
            entry.target_group = grp_name
            return

    if "jmp2.uk/plu-" in url_low:
        if PARAMOUNT_PLUTO_RE.search(text):
            entry.target_group = "Paramount Global"
        else:
            entry.target_group = "Pluto TV"
        return

    for grp_name, pattern in GLOBAL_BRAND_RULES:
        if re.search(pattern, text):
            entry.target_group = grp_name
            return

    if iso == "ES" and entry.source_name == "tdtchannels":
        if "demarcacion" in grp_fold:
            entry.target_group = "España TDT Demarcaciones"
            return
        if entry.scope_tag in ("Reg", "Prov", "Loc"):
            entry.target_group = "España Locales"
            return

    if iso in SINGLE_COUNTRY_GROUP_MAP:
        entry.target_group = SINGLE_COUNTRY_GROUP_MAP[iso]
        return
    if iso in ARUBA_BELICE_ISOS:
        entry.target_group = "Aruba / Belice"
        entry.sub_iso = iso
        return
    if iso in CURAZAO_SXM_ISOS:
        entry.target_group = "Curazao / Sint Maarten"
        entry.sub_iso = iso
        return
    if iso in CARIBE_CEAM_ISOS:
        entry.target_group = "Centroamérica / Caribe"
        entry.sub_iso = iso
        return
    if iso in EUROPA_ISOS:
        entry.target_group = "Europa"
        entry.sub_iso = "GB" if iso == "UK" else iso
        return
    if iso in ASIA_ISOS:
        entry.target_group = "Asia"
        entry.sub_iso = iso
        return
    if iso in AFRICA_ISOS:
        entry.target_group = "África"
        entry.sub_iso = iso
        return
    if iso in OCEANIA_ISOS:
        entry.target_group = "Oceanía"
        entry.sub_iso = iso
        return

    for grp_name, pattern in GENERAL_RULES:
        if re.search(pattern, text):
            entry.target_group = grp_name
            return
    entry.target_group = "General"
STREAM_INF_BW_RE = re.compile(r"(?i)BANDWIDTH=(\d+)")
STREAM_INF_RES_RE = re.compile(r"(?i)RESOLUTION=(\d+)x(\d+)")
SCOPE_RANK: Dict[str, int] = {
    "Nac": 0,
    "Int": 1,
    "Reg": 2,
    "Prov": 3,
    "Loc": 4,
    "Rad": 5,
}
CONTINENT_MULTI_GROUPS: Set[str] = {
    "Aruba / Belice",
    "Curazao / Sint Maarten",
    "Centroamérica / Caribe",
    "Europa",
    "Asia",
    "África",
    "Oceanía",
}

def extract_probe_headers(entry: ChannelEntry) -> Dict[str, str]:
    headers: Dict[str, str] = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    for line in entry.vlc_opts:
        low = line.lower()
        if low.startswith("#extvlcopt:http-user-agent="):
            headers["User-Agent"] = line.split("=", 1)[1].strip()
        elif low.startswith(("#extvlcopt:http-referrer=", "#extvlcopt:http-referer=")):
            headers["Referer"] = line.split("=", 1)[1].strip()
    for line in entry.kodi_props:
        if "stream_headers=" in line.lower():
            raw_hdrs = line.split("stream_headers=", 1)[1].strip()
            for part in raw_hdrs.split("&"):
                if "=" in part:
                    hk, hv = part.split("=", 1)
                    headers[hk.strip()] = urllib.parse.unquote(hv.strip())
    return headers

def probe_stream_entry(entry: ChannelEntry) -> None:
    if not entry.direct_playable or entry.expired:
        entry.probe_ok = False
        entry.discard_reason = "no_directo_o_expirado"
        return
    headers = extract_probe_headers(entry)
    t0 = time.monotonic()
    body = ""
    final_url = entry.url
    for attempt in range(2):
        req = urllib.request.Request(entry.url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=PROBE_TIMEOUT, context=SSL_CTX) as resp:
                status = getattr(resp, "status", 200)
                if not (200 <= status < 400):
                    continue
                raw = resp.read(262144)
                final_url = resp.geturl() or entry.url
                body = decode_bytes_tolerant(raw, resp.headers.get("Content-Encoding", ""))
                if not is_html_error_page(body):
                    break
        except Exception:
            if attempt == 0:
                time.sleep(0.6)
    if not body or is_html_error_page(body):
        entry.probe_ok = False
        entry.discard_reason = "http_o_html"
        return
    entry.final_url = final_url
    entry.probe_latency = max(0.001, time.monotonic() - t0)
    if "#EXTM3U" not in body.upper():
        entry.probe_ok = True
        entry.probe_speed = len(body) / entry.probe_latency
        return
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    best_bw = 0
    best_h = 0
    variant_url = ""
    if any(ln.upper().startswith("#EXT-X-STREAM-INF") for ln in lines):
        entry.probe_adaptive = True
        for idx, ln in enumerate(lines):
            if not ln.upper().startswith("#EXT-X-STREAM-INF"):
                continue
            bw_m = STREAM_INF_BW_RE.search(ln)
            res_m = STREAM_INF_RES_RE.search(ln)
            bw = int(bw_m.group(1)) if bw_m else 0
            h = int(res_m.group(2)) if res_m else 0
            nxt = lines[idx + 1] if idx + 1 < len(lines) and not lines[idx + 1].startswith("#") else ""
            if nxt and (bw >= best_bw or not variant_url):
                best_bw = bw
                best_h = max(best_h, h)
                variant_url = urllib.parse.urljoin(final_url, nxt)
        entry.probe_bandwidth = best_bw
        entry.probe_height = best_h
        if variant_url:
            try:
                vreq = urllib.request.Request(variant_url, headers=headers)
                with urllib.request.urlopen(vreq, timeout=PROBE_TIMEOUT, context=SSL_CTX) as vresp:
                    vraw = vresp.read(262144)
                    body = decode_bytes_tolerant(vraw, vresp.headers.get("Content-Encoding", ""))
                    final_url = vresp.geturl() or variant_url
            except Exception:
                pass
    seg_urls = [
        urllib.parse.urljoin(final_url, ln)
        for ln in body.splitlines()
        if ln.strip() and not ln.strip().startswith("#")
    ]
    if not seg_urls:
        entry.probe_ok = False
        entry.discard_reason = "sin_segmentos"
        return
    total_bytes = 0
    seg_elapsed = 0.0
    for surl in seg_urls[-PROBE_SEGMENTS:]:
        st0 = time.monotonic()
        try:
            sreq = urllib.request.Request(surl, headers=headers)
            with urllib.request.urlopen(sreq, timeout=PROBE_TIMEOUT, context=SSL_CTX) as sresp:
                chunk = sresp.read(131072)
                if not chunk:
                    continue
                total_bytes += len(chunk)
                seg_elapsed += max(0.001, time.monotonic() - st0)
        except Exception:
            continue
    if total_bytes == 0:
        entry.probe_ok = False
        entry.discard_reason = "segmentos_caidos"
        return
    entry.probe_ok = True
    entry.probe_speed = total_bytes / max(0.001, seg_elapsed)
NUMERIC_IP_HOST_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")

def is_numeric_ip_url(url: str) -> bool:
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").strip()
        return bool(NUMERIC_IP_HOST_RE.match(host))
    except Exception:
        return False

def candidate_sort_key(entry: ChannelEntry) -> tuple:
    is_https = 0 if entry.url.lower().startswith("https://") else 1
    is_cdn = 0 if not is_numeric_ip_url(entry.url) else 1
    adaptive = 0 if entry.probe_adaptive else 1
    has_meta = 0 if (entry.tvg_id and entry.tvg_logo) else (1 if (entry.tvg_id or entry.tvg_logo) else 2)
    return (
        0 if entry.probe_ok else 1,
        -round(entry.probe_speed, 1),
        round(entry.probe_latency, 3),
        is_https,
        adaptive,
        is_cdn,
        -entry.probe_height,
        -entry.probe_bandwidth,
        has_meta,
        entry.source_rank,
    )

def format_display_title(entry: ChannelEntry) -> str:
    if entry.target_group in COUNTRY_CONTINENT_GROUPS:
        iso = entry.sub_iso or entry.country_iso
        if iso:
            return f"{iso} {entry.scope_tag} | {entry.clean_name}"
        return f"{entry.scope_tag} | {entry.clean_name}"
    return entry.clean_name

def render_entry_lines(entry: ChannelEntry) -> List[str]:
    attrs: List[str] = []
    if entry.tvg_id:
        attrs.append(f'tvg-id="{entry.tvg_id}"')
    if entry.tvg_name:
        attrs.append(f'tvg-name="{entry.tvg_name}"')
    if entry.tvg_logo:
        attrs.append(f'tvg-logo="{entry.tvg_logo}"')
    attrs.append(f'group-title="{entry.target_group}"')
    title = format_display_title(entry)
    lines = [f"#EXTINF:-1 {' '.join(attrs)},{title}"]
    lines.extend(entry.vlc_opts)
    lines.extend(entry.kodi_props)
    lines.append(entry.url)
    return lines

def write_atomic_m3u(target: Path, epg_urls: Sequence[str], entries: Sequence[ChannelEntry]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    header = (
        f'#EXTM3U url-tvg="{",".join(epg_urls)}"'
        if epg_urls
        else "#EXTM3U"
    )
    body_lines: List[str] = [header]
    for entry in entries:
        body_lines.extend(render_entry_lines(entry))
    content = "\n".join(body_lines) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", suffix=".m3u", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise

def entry_sort_key(entry: ChannelEntry) -> tuple:
    grp_idx = GROUP_ORDER.get(entry.target_group, len(ALL_GROUPS))
    sub_iso = (entry.sub_iso or "") if entry.target_group in CONTINENT_MULTI_GROUPS else ""
    in_country = entry.target_group in COUNTRY_CONTINENT_GROUPS
    scope_idx = SCOPE_RANK.get(entry.scope_tag, 9) if in_country else 0
    return (grp_idx, sub_iso, scope_idx, fold_ascii(entry.clean_name), entry.country_iso)

def main() -> int:
    entries, raw_epg_urls = download_all_sources()
    if not entries:
        print("[ERROR] No se obtuvieron entradas de ninguna fuente.")
        return 1
    for entry in entries:
        detect_origin_and_scope(entry)
        classify_channel(entry)
    resolve_and_propagate_logos(entries)

    direct_candidates = [e for e in entries if e.direct_playable and not e.expired]
    print(f"[INFO] Evaluando continuidad real de {len(direct_candidates)} señales candidatas...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=24) as pool:
        list(pool.map(probe_stream_entry, direct_candidates))

    seen_stream_keys: Set[str] = set()
    backup_entries: List[ChannelEntry] = []
    for entry in sorted(entries, key=candidate_sort_key):
        key = normalize_dedup_key(
            entry.final_url if entry.probe_ok and entry.final_url else entry.url,
            entry.vlc_opts,
            entry.kodi_props,
        )
        if key in seen_stream_keys:
            continue
        seen_stream_keys.add(key)
        backup_entries.append(entry)

    grouped_channels: Dict[Tuple[str, str, str], List[ChannelEntry]] = {}
    for entry in backup_entries:
        if not entry.direct_playable or entry.expired or not entry.probe_ok:
            continue
        ch_key = (
            entry.target_group,
            entry.sub_iso or entry.country_iso or "INT",
            fold_ascii(entry.clean_name),
        )
        grouped_channels.setdefault(ch_key, []).append(entry)

    winners: List[ChannelEntry] = []
    for ch_key, cands in grouped_channels.items():
        cands.sort(key=candidate_sort_key)
        winner = cands[0]
        if not winner.tvg_id:
            for alt in cands[1:]:
                if alt.tvg_id:
                    winner.tvg_id = alt.tvg_id
                    break
        if not winner.tvg_logo:
            for alt in cands[1:]:
                if alt.tvg_logo:
                    winner.tvg_logo = alt.tvg_logo
                    break
        winners.append(winner)

    winners.sort(key=entry_sort_key)
    backup_entries.sort(key=entry_sort_key)
    if len(winners) < MIN_VALID_CHANNELS:
        print(
            f"[ERROR] Solo {len(winners)} canales válidos (mínimo {MIN_VALID_CHANNELS}); "
            "se conserva intacta la lista anterior."
        )
        return 1

    epg_urls = consolidate_epg_urls(raw_epg_urls)
    write_atomic_m3u(OUTPUT_BACKUP, epg_urls, backup_entries)
    write_atomic_m3u(OUTPUT_MAIN, epg_urls, winners)
    print(
        f"[OK] Publicados {len(winners)} canales en {OUTPUT_MAIN} "
        f"({len(backup_entries)} en {OUTPUT_BACKUP}) y {len(epg_urls)} guías EPG."
    )
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
