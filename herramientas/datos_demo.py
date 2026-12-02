"""Genera una base de datos de DEMOSTRACIÓN con visitantes ficticios para probar el panel.

Uso:
    python herramientas/datos_demo.py                     → crea data/demo.db (90 días, ~700 clientes)
    python herramientas/datos_demo.py --db otra.db --dias 180 --clientes 1500

Nunca la uses sobre la base real (data/BD_CH_PortalCautivo.db): todos los nombres, documentos y contactos son inventados.
"""
from __future__ import annotations

import argparse
import random
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from servidor.base_datos import BaseDatos  # noqa: E402

NOMBRES = ["María", "José", "Luis", "Rosa", "Carlos", "Ana", "Jorge", "Lucía", "Miguel", "Carmen", "Juan", "Sofía",
           "Diego", "Valeria", "Pedro", "Camila", "Andrés", "Daniela", "Ricardo", "Fernanda", "Martín", "Gabriela",
           "Renzo", "Milagros", "César", "Paola", "Álvaro", "Ximena", "Jhon", "Kiara", "Raúl", "Mariana", "Hugo", "Elena"]
APELLIDOS = ["Quispe", "Flores", "Sánchez", "Rodríguez", "García", "Rojas", "Huamán", "Mendoza", "Torres", "Ramírez",
             "Chávez", "Vásquez", "Castillo", "Díaz", "Gutiérrez", "Paredes", "Salazar", "Ramos", "Espinoza", "Cruz",
             "Vargas", "Mamani", "Córdova", "Aguilar", "Medina", "Reyes", "Ñahui", "Lozano"]
EXT_NOMBRES = ["John", "Emma", "Lucas", "Sophie", "Mateo", "Julia", "Liam", "Chiara", "Hiroshi", "Ana Clara", "Tomás", "Isabella"]
EXT_APELLIDOS = ["Smith", "Müller", "Rossi", "Dubois", "Silva", "González", "Tanaka", "Fernández", "Brown", "López"]
DOMINIOS = ["gmail.com"] * 6 + ["hotmail.com"] * 3 + ["outlook.com"] * 2 + ["yahoo.com", "icloud.com"]

LOCALES = [("Lima", 40), ("Huaral", 14), ("Huacho", 12), ("Chancay", 10)]
REGIONES = [("Áncash", 5), ("La Libertad", 4), ("Ica", 4), ("Junín", 4), ("Arequipa", 3), ("Cusco", 2), ("Piura", 2),
            ("Lambayeque", 2), ("Callao", 3), ("Cajamarca", 1), ("Huánuco", 1), ("Lima Provincias", 3)]
PAISES = [("Chile", 4), ("Argentina", 3), ("Colombia", 3), ("Estados Unidos", 3), ("España", 2), ("Ecuador", 2),
          ("Brasil", 2), ("México", 1), ("Francia", 1), ("Alemania", 1), ("Bolivia", 1), ("Venezuela", 2)]
PREFIJOS = {"Chile": "+56", "Argentina": "+54", "Colombia": "+57", "Estados Unidos": "+1", "España": "+34", "Ecuador": "+593",
            "Brasil": "+55", "México": "+52", "Francia": "+33", "Alemania": "+49", "Bolivia": "+591", "Venezuela": "+58"}
# Las 5 antenas del castillo. MAC de ejemplo: en producción se registran solas y se nombran desde el panel.
APS = [("f0:9f:c2:10:00:01", "Explanada", "Exteriores"), ("f0:9f:c2:10:00:02", "Piscina Norte", "Piscinas"),
       ("f0:9f:c2:10:00:03", "Piscina Sur", "Piscinas"), ("f0:9f:c2:10:00:04", "Hotel Camelot", "Hotel"),
       ("f0:9f:c2:10:00:05", "Perla", "Perla")]


def peso_antenas(hora: int, extranjero: bool) -> list[float]:
    """Afluencia típica de cada zona según la hora (Lima)."""
    explanada = 3 if 15 <= hora <= 19 else 2          # atardecer frente al mar
    piscinas = 3.2 if 11 <= hora <= 16 else 0.6       # sol de mediodía
    hotel = 2.6 if hora <= 10 or hora >= 19 else 0.9  # mañana y noche
    perla = 2.4 if hora in (13, 14, 20, 21) else 1.1  # almuerzo y cena
    if extranjero:
        hotel *= 2.2  # los turistas extranjeros se alojan más en el hotel
    return [explanada, piscinas, piscinas * 0.85, hotel, perla]
UAS = [("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148", 34),
       ("Mozilla/5.0 (Linux; Android 15; SM-A556E) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36", 52),
       ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36", 7),
       ("Mozilla/5.0 (Macintosh; Intel Mac OS X 14_6) AppleWebKit/605.1.15 Version/18.1 Safari/605.1.15", 5),
       ("Mozilla/5.0 (X11; CrOS x86_64 14541.0.0) AppleWebKit/537.36 Chrome/131.0 Safari/537.36", 2)]
HORAS = [0, 0, 0, 0, 0, 0, 1, 2, 4, 6, 9, 12, 14, 13, 12, 13, 15, 16, 12, 8, 6, 4, 2, 1]  # pico en la tarde (atardecer)
SEMANA = [1.9, 0.6, 0.55, 0.65, 0.75, 1.1, 2.1]  # domingo..sábado


def elegir(pares):
    return random.choices([p[0] for p in pares], weights=[p[-1] for p in pares])[0]


def sin_tildes(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower().replace(" ", "")


def mac() -> str:
    return "02:" + ":".join(f"{random.randint(0, 255):02x}" for _ in range(5))  # MAC local/aleatoria (no real)


def generar(ruta: Path, dias: int, clientes: int, semilla: int) -> None:
    random.seed(semilla)
    if ruta.exists():
        ruta.unlink()
    for extra in (ruta.with_suffix(".db-wal"), ruta.with_suffix(".db-shm")):
        extra.unlink(missing_ok=True)
    bd = BaseDatos(ruta)
    ahora = datetime.now(timezone.utc)
    inicio = ahora - timedelta(days=dias)
    iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731

    def momento_aleatorio() -> datetime:
        while True:  # crecimiento suave + fines de semana + horas pico (hora de Lima = UTC-5)
            t = random.random() ** 0.8
            d = inicio + timedelta(days=t * dias)
            dia_lima = (d - timedelta(hours=5))
            if random.random() * 2.1 < SEMANA[(dia_lima.weekday() + 1) % 7]:
                hora = random.choices(range(24), weights=HORAS)[0]
                base = dia_lima.replace(hour=hora, minute=random.randint(0, 59), second=random.randint(0, 59))
                d = base + timedelta(hours=5)
                if d <= ahora:
                    return d

    with bd.conexion() as c:
        id_antena = {}
        for m, nombre, zona in APS:
            id_antena[m] = c.execute("INSERT INTO TB_CH_PR_CHBD001_PUNTO_ACCESO (mac, nombre, zona) VALUES (?, ?, ?)", (m, nombre, zona)).lastrowid

        docs_usados = set()
        for _ in range(clientes):
            r = random.random()
            tipo_proc = "local" if r < 0.68 else "region" if r < 0.88 else "pais"
            if tipo_proc == "pais":
                proc = elegir(PAISES)
                nombre, apellido = random.choice(EXT_NOMBRES), random.choice(EXT_APELLIDOS)
                tdoc = random.choices(["PAS", "CE"], weights=[85, 15])[0]
                cel = PREFIJOS[proc] + str(random.randint(10**8, 10**9 - 1))
            else:
                proc = elegir(LOCALES if tipo_proc == "local" else REGIONES)
                nombre, apellido = random.choice(NOMBRES), f"{random.choice(APELLIDOS)}"
                tdoc = random.choices(["DNI", "CE"], weights=[97, 3])[0]
                cel = "+519" + str(random.randint(10**7, 10**8 - 1))
            while True:
                doc = (str(random.randint(10**7, 10**8 - 1)) if tdoc == "DNI" else
                       str(random.randint(10**8, 10**9 - 1)) if tdoc == "CE" else
                       random.choice("ABCDEFGHJKLMNPRSTUVXYZ") + str(random.randint(10**6, 10**7 - 1)))
                if (tdoc, doc) not in docs_usados:
                    docs_usados.add((tdoc, doc))
                    break
            correo = f"{sin_tildes(nombre)}.{sin_tildes(apellido)}{random.randint(1, 999)}@{random.choice(DOMINIOS)}"
            promos = random.random() < (0.68 if tipo_proc != "pais" else 0.42)

            n_visitas = random.choices([1, 2, 3, 4, 6], weights=[74, 15, 6, 3, 2])[0]
            momentos = sorted(momento_aleatorio() for _ in range(n_visitas))
            vid = c.execute(
                """INSERT INTO TB_CH_PR_CHBD001_VISITANTE (tipo_documento, numero_documento, nombre, apellido, correo, celular,
                                              acepta_promociones, total_visitas, creado_en, actualizado_en)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (tdoc, doc, nombre, apellido, correo, cel, int(promos), n_visitas, iso(momentos[0]), iso(momentos[-1])),
            ).lastrowid
            ua = elegir(UAS)
            dmac = mac()
            did = c.execute("INSERT INTO TB_CH_PR_CHBD001_DISPOSITIVO (mac, visitante_id, primera_conexion_en, ultima_conexion_en) VALUES (?, ?, ?, ?)",
                            (dmac, vid, iso(momentos[0]), iso(momentos[-1]))).lastrowid
            for t in momentos:
                hora_lima = (t - timedelta(hours=5)).hour
                ap = random.choices([a[0] for a in APS], weights=peso_antenas(hora_lima, tipo_proc == "pais"))[0]
                estado = "error" if random.random() < 0.015 else "autorizado"
                visita = c.execute(
                    """INSERT INTO TB_CH_PR_CHBD001_VISITA (visitante_id, dispositivo_id, punto_acceso_id, ssid, sitio, ip, user_agent, procedencia_tipo,
                                               procedencia, minutos_otorgados, estado, error, inicio_en, expira_en)
                       VALUES (?, ?, ?, 'Castillo-WiFi', 'default', ?, ?, ?, ?, 240, ?, ?, ?, ?)""",
                    (vid, did, id_antena[ap], f"10.20.{random.randint(0, 3)}.{random.randint(2, 254)}", ua, tipo_proc, proc, estado,
                     "UniFi respondió con error: timeout" if estado == "error" else None,
                     iso(t), iso(t + timedelta(minutes=240)) if estado == "autorizado" else None),
                ).lastrowid
                c.executemany("INSERT INTO TB_CH_PR_CHBD001_CONSENTIMIENTO (visitante_id, visita_id, tipo, es_aceptado, version_terminos, ip, registrado_en) VALUES (?, ?, ?, ?, '2026-11', ?, ?)",
                              [(vid, visita, "terminos", 1, "10.20.0.1", iso(t)), (vid, visita, "promociones", int(promos), "10.20.0.1", iso(t))])
        total = c.execute("SELECT COUNT(*) FROM TB_CH_PR_CHBD001_VISITA").fetchone()[0]
    print(f"✔ Demo creada en {ruta}: {clientes} clientes ficticios, {total} visitas en {dias} días")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default=str(RAIZ / "data" / "demo.db"))
    ap.add_argument("--dias", type=int, default=90)
    ap.add_argument("--clientes", type=int, default=700)
    ap.add_argument("--semilla", type=int, default=2026)
    a = ap.parse_args()
    destino = Path(a.db).resolve()
    if destino.name in ("portal.db", "BD_CH_PortalCautivo.db"):
        sys.exit("✖ No uses esta herramienta sobre la base real. Elige otro nombre, ej. demo.db")
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    generar(destino, a.dias, a.clientes, a.semilla)
