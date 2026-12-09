"""Baja tus entregas de Blackboard y guarda las revisiones de evaluaciones.

Para cada actividad calificable de cada curso:
  - baja los archivos que entregaste, los que van dentro de tus respuestas de
    examen, el enunciado adjunto y lo que el profesor te devolvio corregido;
  - si la actividad es un examen o una respuesta escrita, abre la revision del
    intento en Chrome y la guarda como PDF de pagina completa (igual que
    GoFullPage, pero con texto buscable), PNG y una copia MHTML;
  - deja un resumen.html con la nota, tus comentarios y la retroalimentacion.

Solo toca intentos ENVIADOS y nunca abre un examen en curso. Las preguntas de
un examen (captura y adjuntos de las respuestas) se guardan solo si el intento
ya esta calificado y la fecha de entrega vencio hace mas de MARGEN, para no
exponer una evaluacion que otros siguen rindiendo con prorroga. Un examen sin
fecha de entrega no se captura.

Todo va a la carpeta personal, nunca al Banco compartido:
    <destino>/<curso>/Entregas/<actividad>/Intento N - AAAA-MM-DD/

    python entregas.py                  todos los cursos
    python entregas.py --curso DEVOPS   solo los que contienen ese texto
    python entregas.py --sin-capturas   solo archivos y resumenes
    python entregas.py --recapturar     rehace las capturas existentes
    python entregas.py --curso CURSO --actividad "Examen parcial" --sin-margen
                                        un examen que vencio hace menos de MARGEN
"""
import os, re, sys, json, time, html, argparse, datetime, unicodedata, requests
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
from comun import sanear, destino_base, cargar_perfil, rutas_perfil, raiz_banco, BANCO

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

PERFIL = cargar_perfil()
HOST = os.getenv("BB_HOST", "").rstrip("/")
COOKIE = os.getenv("BB_COOKIE", "")
CHROME = rutas_perfil(PERFIL)["chrome"]
DELAY = 0.7
MARGEN = datetime.timedelta(days=2)  # prorrogas despues de la fecha de entrega
ALTO_MAX = 60000      # px de la revision; mas alto se corta y se avisa
ALTO_PNG = 16000      # Chrome no saca PNG mas altos; ahi queda solo el PDF
LARGO_CARPETA = 60    # Windows sin rutas largas corta en 260 caracteres
LARGO_ARCHIVO = 90

# Estados de intento que significan "ya enviado". InProgress y Suspended
# quedan fuera: abrirlos podria tocar un examen en curso.
ENVIADOS = {"NeedsGrading", "Completed"}
EN_CURSO = {"InProgress", "Suspended", "InProgressFromRecycleBin"}

s = requests.Session()
s.headers.update({"Cookie": COOKIE, "Accept": "application/json"})
_x = re.search(r"xsrf:([0-9a-f-]+)", COOKIE)
if _x:
    s.headers["X-Blackboard-XSRF"] = _x.group(1)
anon = requests.Session()  # la URL firmada se rompe si lleva la cookie de Bb


class SesionVencida(SystemExit):
    pass


def get(path, **p):
    # un corte de red breve no debe tumbar la corrida: tres intentos y, si
    # sigue fallando, None (paginar lo trata como fin de la lista)
    for i in range(3):
        try:
            r = s.get(HOST + path, params=p or None, timeout=30)
            break
        except requests.RequestException as e:
            if i == 2:
                print(f"      (sin respuesta de Blackboard: {type(e).__name__})")
                tot["fallas"] += 1
                return None
            time.sleep(5 * (i + 1))
    time.sleep(DELAY)
    if r.status_code == 401:
        raise SesionVencida("Sesion vencida: vuelve a correr bb-todo con --entregas")
    if r.status_code != 200:
        return None
    try:
        return r.json()
    except ValueError:
        raise SesionVencida("Sesion vencida: vuelve a correr bb-todo con --entregas")


def paginar(path, **p):
    p.setdefault("limit", 100)
    out, nxt, first = [], path, True
    while nxt:
        d = get(nxt, **(p if first else {}))
        first = False
        if not d:
            break
        out += d.get("results", [])
        nxt = d.get("paging", {}).get("nextPage")
    return out


def fecha(iso):
    try:
        return datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except Exception:
        return None


def corto(nombre, largo):
    """sanear() conservando la extension, que el recorte a 120 se llevaba."""
    tallo, ext = os.path.splitext((nombre or "").strip())
    if len(ext) > 10 or " " in ext:  # no era extension: 'Informe v2.0 final'
        tallo, ext = tallo + ext, ""
    ext = ("." + sanear(ext[1:])) if len(ext) > 1 else ""  # sanear quita el punto
    tallo = sanear(tallo)[:largo - len(ext)].rstrip(" .") or "archivo"
    return tallo + ext


def detalle(pk, at):
    """Detalle del intento en la API interna de Ultra, la que usa la pagina.

    La API publica le responde 403 a un estudiante cuando pide los archivos
    de su propio intento. La interna trae studentSubmissionFiles con la URL
    permanente de cada archivo, el texto de la entrega y la retroalimentacion.
    En una actividad grupal la entrega cuelga del intento de grupo.
    """
    if at.get("groupAttemptId"):
        d = get(f"/learn/api/v1/courses/{pk}/gradebook/groupAttempts/{at['groupAttemptId']}",
                expand="attempts,feedbackToUser") or {}
        propio = next((x for x in d.get("attempts", []) if x.get("id") == at["id"]), {})
        d.setdefault("feedbackToUser", propio.get("feedbackToUser"))
        d["gradeId"] = propio.get("gradeId")
        return d
    return get(f"/learn/api/v1/courses/{pk}/gradebook/attempts/{at['id']}",
               expand="feedbackToUser") or {}


def texto(campo):
    return (campo or {}).get("displayText") or (campo or {}).get("rawText") or ""


def incrustados(cuerpo):
    """Archivos e imagenes pegados dentro de un texto HTML de Blackboard:
    <a ... data-bbfile> como en los Documentos Ultra, y <img> que apuntan al
    almacenamiento de Blackboard. La URL sale de resourceUrl o, si no esta
    (las respuestas de un examen), del href del mismo enlace."""
    out = []
    for etiqueta in re.findall(r"<(?:a|img)\b[^>]*>", cuerpo or "", re.I):
        attrs = dict((k.lower(), html.unescape(v)) for k, v in
                     re.findall(r'([\w-]+)="([^"]*)"', etiqueta))
        nombre, url = "", attrs.get("href") or attrs.get("src") or ""
        if attrs.get("data-bbfile"):
            try:
                j = json.loads(attrs["data-bbfile"])
            except ValueError:
                j = {}
            nombre = j.get("linkName") or j.get("displayName") or j.get("fileName") or ""
            url = j.get("resourceUrl") or url
        elif not etiqueta.lower().startswith("<img"):
            continue  # un enlace comun a otra pagina no es un archivo
        url = urljoin(HOST + "/", url)
        if es_de_blackboard(url) and ("bbcswebdav" in url or "/gradebook/submission/" in url):
            out.append((nombre, url))
    return out


def es_de_blackboard(url):
    """La cookie de la sesion solo viaja a Blackboard, nunca a otro host."""
    return urlsplit(url).netloc == urlsplit(HOST).netloc


def textos(d):
    """Todos los strings HTML de una respuesta JSON, para buscarles archivos."""
    if isinstance(d, dict):
        for v in d.values():
            yield from textos(v)
    elif isinstance(d, list):
        for v in d:
            yield from textos(v)
    elif isinstance(d, str) and "<" in d:
        yield d


def respuestas(pk, aid):
    """Preguntas y respuestas de un examen: aqui estan el enunciado adjunto y
    el archivo que subiste como respuesta; la retroalimentacion por pregunta
    (manualFeedback), con el archivo corregido del profesor, viene en
    /grades. En una actividad que no es examen responde 404 y devuelve []."""
    d = get(f"/learn/api/v1/courses/{pk}/gradebook/attempts/{aid}/assessment/answers")
    if not d:
        return []
    g = get(f"/learn/api/v1/courses/{pk}/gradebook/attempts/{aid}/assessment/answers/grades")
    return [x for t in list(textos(d)) + list(textos(g or {})) for x in incrustados(t)]


def bajar(url, nombre, carpeta):
    """Baja un archivo de Blackboard. Devuelve True si quedo en disco.

    Con la cookie, sin seguir redirects: Blackboard responde 302 a una URL
    firmada de su almacenamiento, que se pide aparte y sin cookies porque con
    ellas la firma responde 401. Un 302 que vuelve al mismo host (por ejemplo
    al login, con la sesion vencida) no es un archivo y cuenta como falla.
    """
    r = s.get(url, allow_redirects=False, timeout=60)
    time.sleep(DELAY)
    if r.status_code in (301, 302, 303, 307, 308):
        destino_url = urljoin(url, r.headers.get("Location", ""))
        if es_de_blackboard(destino_url):
            print(f"        FALLA {nombre or url[-40:]} (Blackboard redirige a "
                  f"{urlsplit(destino_url).path[:40]}; sesion vencida o sin permiso)")
            return False
        anon.cookies.clear()
        r = anon.get(destino_url, timeout=180, stream=True)
    elif r.status_code == 200:
        r = s.get(url, timeout=180, stream=True)
    if r.status_code != 200:
        print(f"        FALLA {nombre or url[-40:]} ({r.status_code})")
        return False
    if "text/html" in r.headers.get("Content-Type", "") and not nombre.lower().endswith((".html", ".htm")):
        r.close()
        print(f"        FALLA {nombre or url[-40:]} (llego una pagina web, no el archivo)")
        return False
    destino = carpeta / nombre
    n = r.headers.get("Content-Length")
    if destino.exists() and n and n.isdigit() and destino.stat().st_size == int(n):
        r.close()
        print(f"        ya esta  {nombre}")
        return True
    tmp = carpeta / (nombre + ".parcial")
    try:
        with tmp.open("wb") as fh:
            for chunk in r.iter_content(65536):
                fh.write(chunk)
        tmp.replace(destino)
    finally:
        r.close()
        tmp.unlink(missing_ok=True)
    print(f"        {destino.stat().st_size/1048576:6.2f} MB  {nombre}")
    return True


def resumen(carpeta, curso, col, at, det):
    """Nota, comentarios y retroalimentacion en un HTML que se abre solo."""
    def bloque(titulo, cuerpo):
        return f"<h2>{titulo}</h2><div>{cuerpo}</div>" if cuerpo else ""
    nota = (at.get("displayGrade") or {}).get("score", at.get("score"))
    maximo = (col.get("score") or {}).get("possible")
    archivos = "".join(f"<li>{html.escape(f.get('name') or '')}</li>"
                       for f in det.get("studentSubmissionFiles") or [])
    cab = (f"<h1>{html.escape(col.get('name') or '')}</h1>"
           f"<p>{html.escape(curso)} &middot; enviado el "
           f"{html.escape((det.get('attemptDate') or at.get('created') or '')[:16])}"
           + (f" &middot; grupo {html.escape(det['groupName'])}" if det.get("groupName") else "")
           + (f" &middot; nota {nota} / {maximo}" if nota is not None else "") + "</p>")
    cuerpo = (bloque("Tu entrega (texto)", texto(det.get("studentSubmission")))
              + bloque("Archivos entregados", f"<ul>{archivos}</ul>" if archivos else "")
              + bloque("Tus comentarios", texto(det.get("studentComments")))
              + bloque("Retroalimentacion del profesor", texto(det.get("feedbackToUser"))))
    (carpeta / "resumen.html").write_text(
        f"<!DOCTYPE html><meta charset='utf-8'><title>{html.escape(col.get('name') or '')}</title>"
        f"<body style='font-family:sans-serif;max-width:50em;margin:2em auto'>{cab}{cuerpo}</body>",
        encoding="utf-8")


# --- captura de la revision (el reemplazo de GoFullPage) ---------------------

# Ultra pinta la revision en un panel de alto fijo con scroll propio, asi que
# una captura normal corta todo lo que queda bajo el pliegue y soltar el CSS
# no basta (los contenedores de arriba siguen midiendo 100vh). Lo que si
# funciona es medir cuanto le sobra al panel y agrandar la ventana en esa
# medida: el panel deja de necesitar scroll y se ve entero.
SOBRA = """
() => {
  let extra = 0;
  for (const el of document.querySelectorAll('*')) {
    if (!/(auto|scroll)/.test(getComputedStyle(el).overflowY)) continue;
    extra = Math.max(extra, el.scrollHeight - el.clientHeight);
  }
  return Math.max(extra, document.documentElement.scrollHeight - window.innerHeight);
}
"""

# Despliega preguntas y secciones plegadas. Solo acordeones: se saltan los
# menus (aria-haspopup) y la navegacion, y nada que diga enviar o borrar.
DESPLEGAR = """
() => {
  let n = 0;
  const zona = document.querySelector('[role=dialog], .bb-offcanvas-panel, main') || document;
  for (const b of zona.querySelectorAll('button[aria-expanded="false"]')) {
    if (b.getAttribute('aria-haspopup')) continue;
    if (b.closest('nav, header, [role=menu], [role=navigation], form')) continue;
    if (/enviar|entregar|borrar|eliminar|comenzar|iniciar|submit|delete|start/i.test(b.innerText)) continue;
    b.click(); n++;
  }
  return n;
}
"""


class Capturador:
    def __init__(self):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        try:
            # siempre sin ventana: page.pdf() solo existe en Chrome headless
            self.ctx = self.pw.chromium.launch_persistent_context(
                str(CHROME), channel="chrome", headless=True,
                viewport={"width": 1280, "height": 900},
                args=["--no-first-run", "--no-default-browser-check"])
        except Exception:
            self.pw.stop()
            raise
        estado = CHROME / "estado.json"
        if estado.exists():
            try:
                self.ctx.add_cookies(json.loads(estado.read_text(encoding="utf-8")))
            except Exception:
                pass
        self.pg = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()

    def capturar(self, url, carpeta):
        pg = self.pg
        try:
            return self._capturar(pg, url, carpeta)
        finally:
            pg.set_viewport_size({"width": 1280, "height": 900})

    def _capturar(self, pg, url, carpeta):
        pg.goto(url, wait_until="domcontentloaded", timeout=60000)
        try:
            pg.wait_for_load_state("networkidle", timeout=30000)
        except Exception:
            pass
        pg.wait_for_timeout(3000)
        if "/login" in pg.url:
            raise RuntimeError("la sesion de Chrome no esta iniciada")
        if "student-submission-view" not in pg.url:
            raise RuntimeError(f"Blackboard redirigio a {pg.url[len(HOST):][:60]}")
        pg.evaluate(DESPLEGAR)
        pg.wait_for_timeout(1500)
        # agrandar la ventana lo que le sobra al panel, hasta que no sobre
        # nada; se repite porque lo diferido carga al hacerse visible
        alto, cortado = 900, False
        for _ in range(8):
            sobra = int(pg.evaluate(SOBRA))
            if sobra < 10:
                break
            alto += sobra + 20
            if alto > ALTO_MAX:
                alto, cortado = ALTO_MAX, True
            pg.set_viewport_size({"width": 1280, "height": alto})
            try:
                pg.wait_for_load_state("networkidle", timeout=15000)
            except Exception:
                pass
            pg.evaluate(DESPLEGAR)
            pg.wait_for_timeout(1500)
            if cortado:
                break
        # PDF de una sola pagina tan alta como la revision, como GoFullPage
        pg.emulate_media(media="screen")
        pg.pdf(path=str(carpeta / "revision.parcial.pdf"), width="1280px",
               height=f"{alto}px", print_background=True)
        cdp = self.ctx.new_cdp_session(pg)
        mhtml = cdp.send("Page.captureSnapshot", {"format": "mhtml"})["data"]
        # bytes y no write_text: en Windows el modo texto vuelve cada CRLF
        # del MIME en CR CR LF y el MHTML queda ilegible
        (carpeta / "revision.mhtml").write_bytes(mhtml.encode("utf-8"))
        if alto <= ALTO_PNG:
            pg.screenshot(path=str(carpeta / "revision.png"))
        # el PDF marca el intento como hecho: se escribe al final, completo
        (carpeta / "revision.parcial.pdf").replace(carpeta / "revision.pdf")
        return alto, cortado

    def cerrar(self):
        try:
            estado = CHROME / "estado.json"
            estado.write_text(json.dumps(self.ctx.cookies()), encoding="utf-8")
            os.chmod(estado, 0o600)
        except Exception:
            pass
        try:
            self.ctx.close()
        except Exception:
            pass
        try:
            self.pw.stop()
        except Exception:
            pass


def url_revision(pk, col, at, det):
    """Pagina de revision de un intento en Ultra, la misma a la que lleva un
    clic en la evaluacion desde Calificaciones."""
    cid, gid = col.get("contentId"), det.get("gradeId")
    if not cid or not gid:
        return None
    return (f"{HOST}/ultra/courses/{pk}/grades/student-submission-view?"
            f"contentId={cid}&gradeId={gid}&attemptId={at['id']}")


def cerrada(col, at):
    """True si el examen ya no lo rinde nadie: intento calificado y fecha de
    entrega vencida hace mas de MARGEN. Sin fecha de entrega no se sabe."""
    due = fecha((col.get("grading") or {}).get("due") or "")
    if at.get("status") != "Completed":
        return False, "aun no calificado"
    if not due:
        return False, "sin fecha de entrega, podria seguir abierta"
    if due > AHORA:
        return False, "la evaluacion sigue abierta"
    if due + (datetime.timedelta(0) if a.sin_margen else MARGEN) > AHORA:
        return False, "en plazo de prorroga (usa --sin-margen si ya cerro para todos)"
    return True, ""


# --- recorrido ---------------------------------------------------------------

def carpetas_unicas(nombres):
    """Nombre de carpeta corto y unico por actividad; dos actividades que
    sanean igual reciben (2), (3)..."""
    out, usados = {}, set()
    for clave, nombre in nombres:
        n = corto(nombre, LARGO_CARPETA)
        base_n, i = n, 2
        while n.lower() in usados:
            n = f"{base_n[:LARGO_CARPETA - 5]} ({i})"
            i += 1
        usados.add(n.lower())
        out[clave] = n
    return out


def procesar_intento(pk, curso, col, carpeta_col, n, at):
    dia = (at.get("attemptDate") or at.get("created") or "")[:10]
    carpeta = carpeta_col / f"Intento {n} - {dia}"
    carpeta.mkdir(parents=True, exist_ok=True)
    det = detalle(pk, at)
    resumen(carpeta, curso, col, at, det)
    entregados = [(f.get("name") or (f.get("file") or {}).get("fileName") or "",
                   (f.get("file") or {}).get("permanentUrl"))
                  for f in det.get("studentSubmissionFiles") or []]
    entregados = [(nm, urljoin(HOST + "/", u)) for nm, u in entregados if u]
    otros = (incrustados(texto(det.get("studentSubmission")))
             + incrustados(texto(det.get("feedbackToUser"))))
    examen_cerrado, motivo = cerrada(col, at)
    # las respuestas de un examen solo se piden si ya esta cerrado
    if examen_cerrado:
        otros += respuestas(pk, at["id"])

    vistos, usados = set(), {"resumen.html", "revision.pdf", "revision.png", "revision.mhtml"}
    for nombre, url in entregados + otros:
        if url in vistos:
            continue
        vistos.add(url)
        if not nombre:  # imagen sin nombre: el final de la ruta, decodificado
            nombre = unquote(urlsplit(url).path.rsplit("/", 1)[-1]) or "imagen"
        # dos archivos con el mismo nombre (el enunciado y tu respuesta
        # suelen llamarse parecido) no se pisan
        nombre = corto(nombre, LARGO_ARCHIVO)
        tallo, ext = os.path.splitext(nombre)
        i = 2
        while nombre.lower() in usados:
            nombre = f"{tallo[:LARGO_ARCHIVO - len(ext) - 5]} ({i}){ext}"
            i += 1
        usados.add(nombre.lower())
        try:
            ok = bajar(url, nombre, carpeta)
        except SesionVencida:
            raise
        except Exception as e:  # red o disco: se anota y se sigue
            print(f"        FALLA {nombre} ({type(e).__name__}: {str(e)[:60]})")
            ok = False
        tot["archivos" if ok else "fallas"] += 1

    # una entrega con archivos ya esta completa; un examen o una respuesta
    # escrita se captura aunque traiga archivos dentro
    if entregados or a.sin_capturas:
        return
    if not examen_cerrado:
        print(f"        sin captura: {motivo}")
        tot["omitidas"] += 1
        return
    if (carpeta / "revision.pdf").exists() and not a.recapturar:
        print("        ya esta  revision.pdf")
        return
    url = url_revision(pk, col, at, det)
    if not url:
        print("        sin captura: la columna no apunta a un contenido")
        tot["omitidas"] += 1
        return
    global cap
    try:
        cap = cap or Capturador()
        alto, cortado = cap.capturar(url, carpeta)
        tot["capturas"] += 1
        aviso = f", CORTADA en {ALTO_MAX} px" if cortado else ""
        print(f"        captura  revision.pdf ({alto} px de alto{aviso})")
    except Exception as e:
        tot["fallas"] += 1
        print(f"        FALLA captura ({str(e)[:80]})")
        (carpeta / "revision.parcial.pdf").unlink(missing_ok=True)


ap = argparse.ArgumentParser(description="Entregas y revisiones de evaluaciones")
ap.add_argument("--curso", default="", help="filtrar por texto en el nombre del curso")
ap.add_argument("--destino", default=None, help="carpeta base (por defecto la personal)")
ap.add_argument("--sin-capturas", action="store_true", help="no abrir Chrome")
ap.add_argument("--recapturar", action="store_true", help="rehacer capturas existentes")
ap.add_argument("--actividad", default="", help="filtrar por texto en el nombre de la actividad")
ap.add_argument("--sin-margen", action="store_true",
                help="capturar apenas vence la fecha de entrega, sin esperar MARGEN")
a = ap.parse_args()

if not HOST or not COOKIE:
    raise SystemExit("Falta BB_HOST o BB_COOKIE en .env")
base = destino_base(a.destino)


def en_el_banco(ruta):
    """Las entregas llevan tu nombre, tu codigo y tus notas: nunca al Banco.
    Se compara normalizado (macOS escribe la A con tilde en NFD) y contra la
    raiz real del Banco, por si BB_BANCO apunta a un acceso con otro nombre."""
    nfc = lambda x: unicodedata.normalize("NFC", str(x)).casefold()
    if nfc(BANCO) in nfc(ruta):
        return True
    rb = raiz_banco()
    if not rb:
        return False
    try:
        r, b = Path(ruta).resolve(), rb.resolve()
    except OSError:
        return False
    return r == b or b in r.parents


if en_el_banco(base):
    print("Las entregas son personales y no van al Banco compartido. "
          "Usa otra carpeta en --destino o BB_DESTINO.")
    sys.exit(3)  # bb_todo lo distingue de una falla que se arregla reintentando
tot = {"intentos": 0, "archivos": 0, "capturas": 0, "omitidas": 0, "fallas": 0}
me = get("/learn/api/public/v1/users/me")
if not me:
    raise SystemExit("No autentico (sesion vencida o sin red): vuelve a correr bb-todo con --entregas")
UID = me["id"]
AHORA = datetime.datetime.now(datetime.timezone.utc)
cap = None
# cada cuenta en su propia carpeta, para que dos perfiles no se mezclen
ENTREGAS = "Entregas" + (f" - {PERFIL}" if PERFIL else "")

try:
    for m in paginar(f"/learn/api/v1/users/{UID}/memberships", expand="course"):
        c = m.get("course") or {}
        curso = c.get("name") or c.get("courseId") or ""
        pk = c.get("id")
        if not pk or (a.curso and a.curso.lower() not in curso.lower()):
            continue
        cols = paginar(f"/learn/api/public/v1/courses/{pk}/gradebook/columns")
        hechos = []
        if a.actividad:
            cols = [c for c in cols if a.actividad.lower() in (c.get("name") or "").lower()]
        for col in cols:
            # La v1 publica con userId responde 403 a un estudiante; la v2 sin
            # filtro devuelve solo los intentos propios.
            todos = [t for t in paginar(
                f"/learn/api/public/v2/courses/{pk}/gradebook/columns/{col['id']}/attempts")
                if t.get("userId") == UID]
            if any(t.get("status") in EN_CURSO for t in todos):
                print(f"\n  (salto {col.get('name')}: tienes un intento en curso)")
                continue
            intentos = [t for t in todos if t.get("status") in ENVIADOS]
            if intentos:
                hechos.append((col, intentos))
        if not hechos:
            continue
        print(f"\n{curso}  ({len(hechos)} actividades con entrega)")
        nombres = carpetas_unicas((col["id"], col.get("name") or col["id"]) for col, _ in hechos)
        for col, intentos in hechos:
            print(f"  {col.get('name')}")
            intentos.sort(key=lambda t: t.get("attemptDate") or t.get("created") or "")
            carpeta_col = base / sanear(curso) / ENTREGAS / nombres[col["id"]]
            for n, at in enumerate(intentos, 1):
                tot["intentos"] += 1
                try:
                    procesar_intento(pk, curso, col, carpeta_col, n, at)
                except SesionVencida:
                    raise
                except Exception as e:  # un intento roto no tumba la corrida
                    tot["fallas"] += 1
                    print(f"        FALLA intento ({type(e).__name__}: {str(e)[:80]})")
finally:
    if cap:
        cap.cerrar()
    print(f"\n{tot['intentos']} intentos enviados, {tot['archivos']} archivos, "
          f"{tot['capturas']} capturas, {tot['omitidas']} sin captura, {tot['fallas']} fallas")
    print(f"en {base}")
