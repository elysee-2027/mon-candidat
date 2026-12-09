#!/usr/bin/env python3
"""Applique data/relecture.json (exporté par tools/relecture.html) :  python3 tools/apply_relecture.py [--dry]

- position validée  -> statut "valide"
- position corrigée -> nouveau score, statut "valide", motif dans "note"
- position rejetée  -> retirée de positions.json et archivée dans data/positions_rejetees.json
- question à reformuler -> affichée en fin de rapport : à reporter dans tools/build_questions.py (source des questions)

Idempotent : à relancer après chaque exécution de tools/gen.py, qui régénère positions.json."""
import json, sys, pathlib
root = pathlib.Path(__file__).resolve().parent.parent
dry = "--dry" in sys.argv

def empreinte(p):
    """Empreinte de la version relue d'une position : FNV-1a 32 bits sur « niveau|citation » en UTF-8. Le score et la note n'y
    entrent pas (une correction les modifie). Même calcul dans tools/fusion_relecture.py et dans la page de relecture (JS)."""
    h = 0x811C9DC5
    for b in f'{p["niveau"]}|{p.get("citation") or ""}'.encode("utf-8"):
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"
R = json.load(open(root / "data/relecture.json", encoding="utf-8")); rel, exporte = R["questions"], R.get("exporte_le", "")
pf = root / "data/positions.json"
pos = json.load(open(pf, encoding="utf-8"))
rejf = root / "data/positions_rejetees.json"
rej = json.load(open(rejf, encoding="utf-8")) if rejf.exists() else []
rejkeys = {(r["question"], r["candidat"]) for r in rej}
kept, n = [], {"valide": 0, "corrige": 0, "rejete": 0, "apres": 0}
for p in pos:
    d = rel.get(p["question"], {}).get("positions", {}).get(p["candidat"])
    if not d: kept.append(p); continue
    # Une décision ne s'applique qu'à la version de la position qui a été relue.
    # - Décision avec empreinte (tools/fusion_relecture.py, page de relecture) : l'empreinte doit correspondre (niveau + citation).
    # - Décision sans empreinte (exports antérieurs au 8 décembre 2026) : la position doit avoir été consultée avant le jour de
    #   l'export (« >= » et non « > » : une position remplacée le jour même ne doit pas hériter de l'ancienne décision).
    if (d["empreinte"] != empreinte(p)) if "empreinte" in d else (p.get("source", {}).get("consulte", "") >= exporte):
        n["apres"] += 1; kept.append(p); continue
    if d["statut"] == "rejete":
        n["rejete"] += 1
        if (p["question"], p["candidat"]) not in rejkeys:
            rej.append({**p, "motif": d.get("note", "")})
        continue
    if d["statut"] == "corrige":
        n["corrige"] += 1
        p["score"] = d["score"]
        if d.get("note"): p["note"] = d["note"]
    else:
        n["valide"] += 1
    p["statut"] = "valide"
    kept.append(p)
print(f'positions : {n["valide"]} validées, {n["corrige"]} corrigées, {n["rejete"]} rejetées, {n["apres"]} modifiées depuis la relecture (laissées en propose) ; {len(kept)} conservées')
enonces = {q["id"]: q["enonce"] for q in json.load(open(root / "data/questions.json", encoding="utf-8"))}
for qid, d in rel.items():
    if d.get("question") == "reformuler":
        fait = d.get("enonce") and enonces.get(qid) == d["enonce"]
        print(f'{"REFORMULÉE (déjà reportée)" if fait else "À REFORMULER"} {qid} : {d.get("enonce") or "(pas de proposition)"}' + (f' — {d["note"]}' if d.get("note") else ""))
if not dry:
    json.dump(kept, open(pf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if rej: json.dump(rej, open(rejf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
