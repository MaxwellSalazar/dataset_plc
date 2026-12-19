# -*- coding: utf-8 -*-
"""Funciones de medición compartidas: UDP (eco con RTT por paquete) y TCP (subida/bajada)."""
import json
import socket
import statistics
import time

UDP_PORT = 5001
TCP_PORT = 5002
CHUNK = 64 * 1024


# ---------------------------------------------------------------- UDP
def prueba_udp(ip, n=100, tam=64, timeout=2.0, intervalo=0.0):
    """Envía n datagramas uno a uno y espera el eco. Devuelve (resumen, registros por paquete).
    - RTT medido con perf_counter en el propio cliente (no depende del reloj del servidor).
    - Se verifica el número de secuencia: un eco tardío NO se atribuye al paquete siguiente.
    - Pérdida = sin eco válido antes del timeout; no hay reintentos."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    registros, tardios = [], 0
    for seq in range(n):
        carga = f"{seq},{time.time_ns()}".encode().ljust(tam, b"#")
        t0 = time.perf_counter()
        sock.sendto(carga, (ip, UDP_PORT))
        limite = t0 + timeout
        rtt = None
        while True:
            restante = limite - time.perf_counter()
            if restante <= 0:
                break
            sock.settimeout(restante)
            try:
                datos, _ = sock.recvfrom(2048)
                t1 = time.perf_counter()
                seq_rx = int(datos.split(b",", 1)[0])
            except socket.timeout:
                break
            except (ValueError, OSError):
                continue
            if seq_rx == seq:
                rtt = (t1 - t0) * 1000
                break
            tardios += 1  # eco de un paquete anterior ya contado como perdido
        registros.append({"seq": seq, "rtt_ms": None if rtt is None else round(rtt, 3),
                          "perdido": int(rtt is None)})
        if intervalo:
            time.sleep(intervalo)
    sock.close()
    rtts = [r["rtt_ms"] for r in registros if r["rtt_ms"] is not None]
    jitter = (statistics.mean(abs(a - b) for a, b in zip(rtts, rtts[1:]))
              if len(rtts) > 1 else None)
    resumen = {
        "enviados": n, "perdidos": n - len(rtts), "ecos_tardios": tardios,
        "rtt_medio_ms": round(statistics.mean(rtts), 3) if rtts else None,
        "rtt_mediana_ms": round(statistics.median(rtts), 3) if rtts else None,
        "rtt_max_ms": max(rtts) if rtts else None,
        "jitter_ms": round(jitter, 3) if jitter is not None else None,
        "tam_paquete_B": tam, "timeout_s": timeout, "intervalo_s": intervalo,
    }
    return resumen, registros


# ---------------------------------------------------------------- TCP
def _mbps(nbytes, seg):
    return round(nbytes * 8 / seg / 1e6, 2) if seg > 0 else 0.0


def prueba_tcp(ip, sentido, segundos=10):
    """sentido='subida' (cliente->servidor) o 'bajada' (servidor->cliente).
    Devuelve dict con Mbps de goodput TCP medido de primer a último byte."""
    s = socket.create_connection((ip, TCP_PORT), timeout=15)
    cmd = ("UP" if sentido == "subida" else "DOWN")
    s.sendall(f"{cmd} {segundos}\n".encode())
    buf = b"\x00" * CHUNK
    if sentido == "subida":
        t0 = time.perf_counter()
        fin = t0 + segundos
        while time.perf_counter() < fin:
            s.sendall(buf)
        s.shutdown(socket.SHUT_WR)
        resp = b""
        while not resp.endswith(b"\n"):
            parte = s.recv(256)
            if not parte:
                break
            resp += parte
        s.close()
        nbytes, seg = resp.decode().split()
        nbytes, seg = int(nbytes), float(seg)  # medido en el receptor (servidor)
    else:
        nbytes, t_ini, t_fin = 0, None, None
        while True:
            parte = s.recv(CHUNK)
            if not parte:
                break
            t_fin = time.perf_counter()
            if t_ini is None:
                t_ini = t_fin
            nbytes += len(parte)
        s.close()
        seg = (t_fin - t_ini) if t_ini is not None and t_fin is not None else 0.0
    return {"sentido": sentido, "bytes": nbytes, "segundos": round(seg, 3),
            "mbps": _mbps(nbytes, seg)}
