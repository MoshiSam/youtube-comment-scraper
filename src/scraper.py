"""
scraper.py — Módulo de extracción de comentarios de YouTube
============================================================
Usa el endpoint InnerTube de YouTube directamente vía requests.
No requiere API Key.
"""

import json
import re
import threading
from collections import Counter
from urllib.parse import parse_qs, urlparse

import requests

# ──────────────────────────────────────────────
#  Constantes
# ──────────────────────────────────────────────

INNERTUBE_API_URL = "https://www.youtube.com/youtubei/v1/next"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

INNERTUBE_CONTEXT = {
    "client": {
        "hl": "es",
        "gl": "US",
        "clientName": "WEB",
        "clientVersion": "2.20241210.00.00",
    }
}

HEADERS = {
    "User-Agent": USER_AGENT,
    "Content-Type": "application/json",
    "X-YouTube-Client-Name": "1",
    "X-YouTube-Client-Version": "2.20241210.00.00",
    "Origin": "https://www.youtube.com",
    "Referer": "https://www.youtube.com/",
}


# ──────────────────────────────────────────────
#  Funciones internas
# ──────────────────────────────────────────────

def _extract_video_id(url: str) -> str:
    """Extrae el video ID de diversas formas de URL de YouTube."""
    url = url.strip()
    # youtu.be/VIDEO_ID
    m = re.match(r"(?:https?://)?youtu\.be/([A-Za-z0-9_-]{11})", url)
    if m:
        return m.group(1)
    # youtube.com/watch?v=VIDEO_ID  o  youtube.com/shorts/VIDEO_ID
    parsed = urlparse(url)
    if "youtube.com" in parsed.netloc or "youtube" in parsed.path:
        qs = parse_qs(parsed.query)
        if "v" in qs:
            return qs["v"][0]
        m2 = re.search(r"/shorts/([A-Za-z0-9_-]{11})", parsed.path)
        if m2:
            return m2.group(1)
    # Tal vez es directamente un video ID
    if re.match(r"^[A-Za-z0-9_-]{11}$", url):
        return url
    raise ValueError(f"No se pudo extraer un video ID de: {url}")


def _get_initial_data(video_id: str, session: requests.Session):
    """Obtiene la página del video y extrae ytInitialData."""
    watch_url = f"https://www.youtube.com/watch?v={video_id}"
    resp = session.get(watch_url, headers={"User-Agent": USER_AGENT})
    resp.raise_for_status()
    html = resp.text

    match = re.search(r"var ytInitialData\s*=\s*(\{.*?\});\s*</script>", html, re.DOTALL)
    if not match:
        match = re.search(r'window\["ytInitialData"\]\s*=\s*(\{.*?\});\s*</script>', html, re.DOTALL)
    if not match:
        raise RuntimeError("No se pudo encontrar ytInitialData en la página del video.")

    return json.loads(match.group(1))


def _find_continuation_tokens(obj, tokens: list):
    """Recorre recursivamente la estructura JSON buscando tokens de continuación."""
    if isinstance(obj, dict):
        if "continuationCommand" in obj:
            tok = obj["continuationCommand"].get("token")
            if tok and len(tok) > 50:
                tokens.append(tok)
        for v in obj.values():
            _find_continuation_tokens(v, tokens)
    elif isinstance(obj, list):
        for item in obj:
            _find_continuation_tokens(item, tokens)


def _find_section_continuation(data: dict) -> str | None:
    """Encuentra el primer continuation token de la sección de comentarios."""
    try:
        tabs = data["contents"]["twoColumnWatchNextResults"]["results"]["results"]["contents"]
        for item in tabs:
            isr = item.get("itemSectionRenderer", {})
            contents = isr.get("contents", [])
            for c in contents:
                if "continuationItemRenderer" in c:
                    cir = c["continuationItemRenderer"]
                    ep = cir.get("continuationEndpoint", {})
                    cmd = ep.get("continuationCommand", {})
                    token = cmd.get("token")
                    if token:
                        return token
    except (KeyError, TypeError):
        pass

    # Fallback: buscar todos los tokens y elegir el primero largo
    all_tokens = []
    _find_continuation_tokens(data, all_tokens)
    if all_tokens:
        return all_tokens[0]

    return None


def _parse_comments_from_mutations(resp_data: dict) -> list[dict]:
    """
    Extrae comentarios del array de mutations en frameworkUpdates.
    YouTube almacena los datos en:
      frameworkUpdates.entityBatchUpdate.mutations[].payload.commentEntityPayload
    """
    comments = []

    mutations = (
        resp_data
        .get("frameworkUpdates", {})
        .get("entityBatchUpdate", {})
        .get("mutations", [])
    )

    for m in mutations:
        payload = m.get("payload", {})
        cep = payload.get("commentEntityPayload")
        if not cep:
            continue

        author_info = cep.get("author", {})
        display_name = author_info.get("displayName", "")

        properties = cep.get("properties", {})
        content = properties.get("content", {}).get("content", "")

        if display_name:
            comments.append({
                "author": display_name,
                "text": content,
            })

    return comments


def _find_next_continuation(resp_data: dict) -> str | None:
    """Busca el siguiente continuation token en la respuesta."""
    endpoints = resp_data.get("onResponseReceivedEndpoints", [])
    for ep in endpoints:
        for key in ["reloadContinuationItemsCommand", "appendContinuationItemsAction"]:
            items = ep.get(key, {}).get("continuationItems", [])
            for item in items:
                if "continuationItemRenderer" in item:
                    cir = item["continuationItemRenderer"]
                    ce = cir.get("continuationEndpoint", {})
                    cmd = ce.get("continuationCommand", {})
                    token = cmd.get("token")
                    if token:
                        return token
                    button = cir.get("button", {}).get("buttonRenderer", {})
                    cmd2 = button.get("command", {}).get("continuationCommand", {})
                    token2 = cmd2.get("token")
                    if token2:
                        return token2
    return None


# ──────────────────────────────────────────────
#  API pública
# ──────────────────────────────────────────────

def extract_comments(
    url: str,
    progress_callback=None,
    stop_event: threading.Event = None,
) -> tuple[Counter, int]:
    """
    Extrae todos los comentarios de un video de YouTube.

    Args:
        url: URL del video de YouTube (acepta varios formatos).
        progress_callback: Función opcional que recibe la cantidad de
                           comentarios extraídos hasta el momento.
        stop_event: threading.Event opcional para detener la extracción.

    Returns:
        Tupla (Counter {autor: cantidad}, total_comentarios).
    """
    video_id = _extract_video_id(url)
    session = requests.Session()

    initial_data = _get_initial_data(video_id, session)
    cont_token = _find_section_continuation(initial_data)

    if not cont_token:
        raise RuntimeError(
            "No se encontró sección de comentarios.\n"
            "Puede que el video no tenga comentarios habilitados "
            "o que YouTube haya cambiado su estructura."
        )

    counter = Counter()
    total = 0
    empty_pages = 0

    while cont_token:
        if stop_event and stop_event.is_set():
            break

        payload = {
            "context": INNERTUBE_CONTEXT,
            "continuation": cont_token,
        }

        try:
            resp = session.post(
                INNERTUBE_API_URL, headers=HEADERS, json=payload, timeout=30
            )
            resp.raise_for_status()
            resp_data = resp.json()
        except requests.RequestException as e:
            raise RuntimeError(f"Error de red al obtener comentarios: {e}")

        comments = _parse_comments_from_mutations(resp_data)

        if not comments:
            empty_pages += 1
            if empty_pages >= 3:
                break
        else:
            empty_pages = 0

        for c in comments:
            counter[c["author"]] += 1
            total += 1

        cont_token = _find_next_continuation(resp_data)

        if progress_callback:
            progress_callback(total)

    return counter, total
