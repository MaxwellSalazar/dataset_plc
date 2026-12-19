# -*- coding: utf-8 -*-
"""Campaña de medición PLC guiada (laptop/cliente). Genera plc_data.csv con trazabilidad real.

Ejemplo:
  python campana.py --ip 192.168.1.50 --operador "C. Cuaical" \
      --cargas "Foco,Motor,Capacitor,Carga inductiva" --distancias 20-100:10 --reps 100
Sin prompts (solo para probar en loopback):  --sin-prompts --ip 127.0.0.1
Reanudar:  python campana.py --reanudar datos/S-20261219-101500
"""
import argparse
import csv
import json
import os
import random
import sys
from datetime import datetime, timezone

from plc_comun import prueba_tcp, prueba_udp

VERSION_CODIGO = "plcbench 1.0"
COLUMNAS = [
    "Prueba N°", "Carga", "Distancia [m]", "Paquetes perdidos", "Subida [Mbps]",
    "Bajada [Mbps]", "Tasa powerline [Mbps]", "Archivo origen",
    "Separación s [m] (derivada)", "ID registro (derivado)",
    "Fecha y hora de prueba (UTC o zona)", "ID sesión real", "Orden real de adquisición",
    "ID resultado Speedtest", "Ruta del resultado bruto Speedtest",
    "Hora lectura de tasa Powerline", "Ruta log UDP original",
    "Versión o ruta del código UDP", "Observaciones de esta fila",
    # extras propios de esta campaña
    "Ruta resultado bruto TCP", "RTT medio [ms]", "Jitter [ms]", "Bloque OK (carga operando)",
]


def rango(txt):  # "20-100:10" -> [20,30,...,100]  |  "20,40,60"
    if "-" in txt and ":" in txt:
        ab, paso = txt.split(":")
        a, b = ab.split("-")
        return list(range(int(a), int(b) + 1, int(paso)))
    return [int(x) for x in txt.split(",")]


def construir_plan(cargas, dists, reps, semilla, aleatorizar):
    """Bloques (carga, d) en orden aleatorio reproducible; las repeticiones van seguidas
    para no mover los adaptadores en cada prueba. La semilla queda guardada."""
    rng = random.Random(semilla)
    cargas = list(cargas)
    if aleatorizar:
        rng.shuffle(cargas)
    plan = []
    for c in cargas:
        ds = list(dists)
        if aleatorizar:
            rng.shuffle(ds)
        plan += [{"carga": c, "d": d, "reps": reps} for d in ds]
    return plan


def ask(txt, defecto=""):
    r = input(txt).strip()
    return r or defecto


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ip")
    ap.add_argument("--operador", default="")
    ap.add_argument("--cargas", default="Foco,Motor,Capacitor,Carga inductiva")
    ap.add_argument("--distancias", default="20-100:10")
    ap.add_argument("--reps", type=int, default=100)
    ap.add_argument("--paquetes", type=int, default=100)
    ap.add_argument("--tam", type=int, default=64, help="bytes por datagrama UDP")
    ap.add_argument("--seg", type=float, default=10, help="segundos por prueba TCP")
    ap.add_argument("--plc1", type=int, default=10, help="posición fija de PLC1 [m] (s = d - plc1)")
    ap.add_argument("--semilla", type=int, default=None)
    ap.add_argument("--sin-aleatorizar", action="store_true")
    ap.add_argument("--sin-prompts", action="store_true")
    ap.add_argument("--salida", default="datos")
    ap.add_argument("--reanudar")
    a = ap.parse_args()

    if a.reanudar:
        carpeta = a.reanudar
        meta = json.load(open(os.path.join(carpeta, "sesion.json"), encoding="utf-8"))
    else:
        if not a.ip:
            sys.exit("Falta --ip del servidor (Raspberry Pi).")
        ahora = datetime.now(timezone.utc)
        sid = "S-" + ahora.strftime("%Y%m%d-%H%M%S")
        semilla = a.semilla if a.semilla is not None else random.randrange(10**6)
        plan = construir_plan([c.strip() for c in a.cargas.split(",")], rango(a.distancias),
                              a.reps, semilla, not a.sin_aleatorizar)
        meta = {"id_sesion": sid, "inicio_utc": ahora.isoformat(), "operador": a.operador,
                "ip_servidor": a.ip, "semilla": semilla, "aleatorizado": not a.sin_aleatorizar,
                "plc1_pos_m": a.plc1, "paquetes": a.paquetes, "tam_B": a.tam, "seg_tcp": a.seg,
                "version_codigo": VERSION_CODIGO, "plan": plan, "equipo": {}}
        carpeta = os.path.join(a.salida, sid)
        os.makedirs(os.path.join(carpeta, "raw"), exist_ok=True)
        if not a.sin_prompts:
            print("Datos del montaje (Enter = dejar 'Desconocido'):")
            for k, p in [("adaptadores", "Modelo/revisión/firmware de los adaptadores PLC"),
                         ("utilidad_plc", "Utilidad TP-Link y versión"),
                         ("router", "Router/switch en el enlace y velocidad negociada"),
                         ("cable", "Tipo/sección y disposición del cable de 100 m"),
                         ("fase", "Fase/circuito y tensión"),
                         ("wifi", "Wi-Fi apagado en laptop y router (s/n)")]:
                meta["equipo"][k] = ask(f"  {p}: ", "Desconocido")
        json.dump(meta, open(os.path.join(carpeta, "sesion.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)

    csv_path = os.path.join(carpeta, "plc_data.csv")
    hechos = set()
    if os.path.exists(csv_path):
        with open(csv_path, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                hechos.add(r["ID registro (derivado)"])
    nuevo = not os.path.exists(csv_path)
    n_prueba = len(hechos)
    ip = meta["ip_servidor"]

    with open(csv_path, "a", encoding="utf-8-sig", newline="") as fcsv:
        w = csv.DictWriter(fcsv, fieldnames=COLUMNAS)
        if nuevo:
            w.writeheader()
        for b, bloque in enumerate(meta["plan"], 1):
            carga, d = bloque["carga"], bloque["d"]
            pendientes = [r for r in range(1, bloque["reps"] + 1)
                          if f"{carga}|d{d}|n{r}" not in hechos]
            if not pendientes:
                continue
            ok_bloque, libre, nota_bloque = "No registrado", "", ""
            print(f"\n=== Bloque {b}/{len(meta['plan'])}: {carga} | PLC2 a d={d} m "
                  f"(s={d - meta['plc1_pos_m']} m) ===")
            if not a.sin_prompts:
                ok_bloque = ask("  ¿Carga conectada y operando? (s/n): ", "No registrado")
                libre = ask("  Tramo libre más allá de PLC2 [m] (Enter = desconocido): ")
                nota_bloque = ask("  Incidencias del bloque (Enter = ninguna): ")
                if ok_bloque.lower().startswith("n"):
                    print("  Bloque omitido (carga no operativa).")
                    continue
            for rep in pendientes:
                idr = f"{carga}|d{d}|n{rep}"
                n_prueba += 1
                t_ini = datetime.now(timezone.utc).astimezone()
                print(f"  [{n_prueba}] {idr}: UDP...", end=" ", flush=True)
                res_udp, pkts = prueba_udp(ip, meta["paquetes"], meta["tam_B"])
                print(f"perdidos={res_udp['perdidos']} rtt={res_udp['rtt_medio_ms']} ms | TCP subida...",
                      end=" ", flush=True)
                up = prueba_tcp(ip, "subida", meta["seg_tcp"])
                print(f"{up['mbps']} | bajada...", end=" ", flush=True)
                down = prueba_tcp(ip, "bajada", meta["seg_tcp"])
                print(f"{down['mbps']}")
                tasa, hora_tasa = "", ""
                if not a.sin_prompts:
                    tasa = ask("     Tasa PowerLine mostrada por la utilidad [Mbps] (Enter = no leída): ")
                    if tasa:
                        hora_tasa = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
                base = os.path.join("raw", f"{n_prueba:04d}_{carga.replace(' ', '_')}_d{d}_n{rep}")
                with open(os.path.join(carpeta, base + "_udp.csv"), "w", newline="", encoding="utf-8") as fu:
                    wu = csv.DictWriter(fu, fieldnames=["seq", "rtt_ms", "perdido"])
                    wu.writeheader()
                    wu.writerows(pkts)
                with open(os.path.join(carpeta, base + "_tcp.json"), "w", encoding="utf-8") as ft:
                    json.dump({"udp": res_udp, "subida": up, "bajada": down}, ft, indent=2)
                obs = "; ".join(x for x in [nota_bloque, f"tramo libre {libre} m" if libre else "",
                                             f"ecos tardíos {res_udp['ecos_tardios']}"
                                             if res_udp["ecos_tardios"] else ""] if x)
                w.writerow({
                    "Prueba N°": n_prueba, "Carga": carga, "Distancia [m]": d,
                    "Paquetes perdidos": res_udp["perdidos"], "Subida [Mbps]": up["mbps"],
                    "Bajada [Mbps]": down["mbps"], "Tasa powerline [Mbps]": tasa,
                    "Archivo origen": os.path.join(carpeta, base + "_tcp.json"),
                    "Separación s [m] (derivada)": d - meta["plc1_pos_m"],
                    "ID registro (derivado)": idr,
                    "Fecha y hora de prueba (UTC o zona)": t_ini.isoformat(timespec="seconds"),
                    "ID sesión real": meta["id_sesion"], "Orden real de adquisición": n_prueba,
                    "ID resultado Speedtest": "No aplica (TCP local)",
                    "Ruta del resultado bruto Speedtest": "No aplica",
                    "Hora lectura de tasa Powerline": hora_tasa,
                    "Ruta log UDP original": os.path.join(carpeta, base + "_udp.csv"),
                    "Versión o ruta del código UDP": meta["version_codigo"],
                    "Observaciones de esta fila": obs,
                    "Ruta resultado bruto TCP": os.path.join(carpeta, base + "_tcp.json"),
                    "RTT medio [ms]": res_udp["rtt_medio_ms"], "Jitter [ms]": res_udp["jitter_ms"],
                    "Bloque OK (carga operando)": ok_bloque,
                })
                fcsv.flush()
    print(f"\nListo. Datos en {csv_path}")


if __name__ == "__main__":
    main()
