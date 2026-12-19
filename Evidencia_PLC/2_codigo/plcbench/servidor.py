# -*- coding: utf-8 -*-
"""Servidor para la Raspberry Pi: eco UDP (5001) + fuente/sumidero TCP (5002).
Uso:  python3 servidor.py"""
import socket
import threading
import time

from plc_comun import CHUNK, TCP_PORT, UDP_PORT


def udp_eco():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("0.0.0.0", UDP_PORT))
    print(f"[UDP] eco escuchando en :{UDP_PORT}")
    while True:
        datos, origen = s.recvfrom(2048)
        s.sendto(datos, origen)  # devuelve exactamente lo recibido


def atender_tcp(conn):
    try:
        linea = b""
        while not linea.endswith(b"\n"):
            linea += conn.recv(1)
        cmd, segundos = linea.decode().split()
        segundos = float(segundos)
        if cmd == "UP":  # el cliente envía; el servidor mide lo recibido
            nbytes, t_ini, t_fin = 0, None, None
            while True:
                parte = conn.recv(CHUNK)
                if not parte:
                    break
                t_fin = time.perf_counter()
                t_ini = t_ini or t_fin
                nbytes += len(parte)
            seg = (t_fin - t_ini) if t_ini else 0.0
            conn.sendall(f"{nbytes} {seg:.6f}\n".encode())
        elif cmd == "DOWN":  # el servidor envía durante N segundos
            buf = b"\x00" * CHUNK
            fin = time.perf_counter() + segundos
            while time.perf_counter() < fin:
                conn.sendall(buf)
    except OSError:
        pass
    finally:
        conn.close()


def tcp_srv():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", TCP_PORT))
    s.listen(4)
    print(f"[TCP] throughput escuchando en :{TCP_PORT}")
    while True:
        conn, _ = s.accept()
        threading.Thread(target=atender_tcp, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    threading.Thread(target=udp_eco, daemon=True).start()
    threading.Thread(target=tcp_srv, daemon=True).start()
    print("Servidor listo. Ctrl+C para detener.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nDetenido.")
