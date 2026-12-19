# -*- coding: utf-8 -*-
"""Auditoría rápida de un plc_data.csv: detecta señales de datos no medidos.
Uso: python auditar.py ruta/plc_data.csv"""
import sys

import pandas as pd

BASE = ["Subida [Mbps]", "Bajada [Mbps]", "Tasa powerline [Mbps]"]
PROV = ["Fecha y hora de prueba (UTC o zona)", "ID sesión real", "Orden real de adquisición",
        "Ruta log UDP original", "Ruta resultado bruto TCP"]


def main(ruta):
    df = pd.read_csv(ruta)
    print(f"Filas: {len(df)} | cargas: {df['Carga'].nunique()} | "
          f"posiciones: {df['Distancia [m]'].nunique()}")
    bloques = df.groupby(["Carga", "Distancia [m]"])
    print(f"Filas por bloque (carga, d): min={bloques.size().min()} máx={bloques.size().max()}")

    print("\n1) Saturación (mismo valor máximo repetido):")
    for c in BASE[:2]:
        vc = df[c].value_counts()
        print(f"   {c}: máx={df[c].max()} aparece {int((df[c] == df[c].max()).sum())} veces "
              f"({(df[c] == df[c].max()).mean():.1%}); valor más frecuente={vc.index[0]} ×{vc.iloc[0]}")

    print("\n2) Bloques idénticos entre cargas:")
    firmas = {}
    for k, g in bloques:
        firmas.setdefault(tuple(sorted(map(tuple, g[BASE].round(2).values))), []).append(k)
    dup = [v for v in firmas.values() if len(v) > 1]
    print("   " + (str(dup) if dup else "ninguno"))

    print("\n3) Repeticiones exactas de filas completas (subida,bajada,tasa) dentro de un bloque:")
    rep = bloques.apply(lambda g: int(g.duplicated(BASE).sum()), include_groups=False)
    print(f"   bloques con duplicados: {int((rep > 0).sum())} de {len(rep)}; máx duplicados: {int(rep.max())}")

    print("\n4) Cobertura de trazabilidad por prueba:")
    for c in PROV:
        if c in df:
            print(f"   {c}: {df[c].notna().mean():.0%} completo")
        else:
            print(f"   {c}: columna ausente")

    print("\n5) Pérdidas:", int(df["Paquetes perdidos"].sum()), "paquetes en total;",
          f"{(df['Paquetes perdidos'] > 0).mean():.1%} de las pruebas con pérdida")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "plc_data.csv")
