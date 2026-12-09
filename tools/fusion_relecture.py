#!/usr/bin/env python3
"""Fusionne les décisions de la page de relecture (base de l'artefact) dans data/relecture.json.

    python3 tools/fusion_relecture.py <dossier> [--dry]

<dossier> contient un fichier JSON par question (decisions/q01.json…), tel qu'enregistré par la lecture de la collection
« decisions » de la page de relecture. Puis lancer tools/apply_relecture.py.

Règles :
- une décision de la base remplace celle de data/relecture.json pour la même position ; les champs de question (question,
  enonce, note) de la base remplacent ceux de data/relecture.json quand ils sont présents ;
- chaque décision portant sur une position présente dans data/positions.json reçoit l'empreinte de cette position (la version
  affichée par la page au moment de la relecture) ;
- une ancienne décision qui ne correspond plus à la position actuelle est abandonnée : empreinte différente, ou, sans
  empreinte, position consultée le jour de l'ancien export ou après ;
- les décisions sur des positions qui n'existent plus sont conservées (une régénération ne doit pas faire revenir une position
  rejetée).
Prérequis : quand une position est remplacée, retirer de la base la décision sur l'ancienne version (sinon elle serait reprise)."""
import json, sys, glob, pathlib, datetime
root = pathlib.Path(__file__).resolve().parent.parent
args = [a for a in sys.argv[1:] if not a.startswith("--")]
if not args: sys.exit(__doc__)
dry = "--dry" in sys.argv

def empreinte(p):  # identique à tools/apply_relecture.py et à la page de relecture
    h = 0x811C9DC5
    for b in f'{p["niveau"]}|{p.get("citation") or ""}'.encode("utf-8"):
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"

relf = root / "data/relecture.json"
old = json.load(open(relf, encoding="utf-8"))
ex_old = old.get("exporte_le", "")
pos = {(p["question"], p["candidat"]): p for p in json.load(open(root / "data/positions.json", encoding="utf-8"))}
archf = root / "data/positions_rejetees.json"
arch = {(p["question"], p["candidat"]): p for p in (json.load(open(archf, encoding="utf-8")) if archf.exists() else [])}
base = {}
for f in sorted(glob.glob(str(pathlib.Path(args[0]) / "**" / "*.json"), recursive=True)):
    base[pathlib.Path(f).stem] = json.load(open(f, encoding="utf-8"))

n = {"base": 0, "anciennes": 0, "perimees": 0, "sans_position": 0}
out = {"version": 1, "exporte_le": datetime.date.today().isoformat(), "questions": {}}
for qid in sorted(set(old["questions"]) | set(base), key=lambda q: (len(q), q)):
    o, b = old["questions"].get(qid, {}), base.get(qid, {})
    res = {k: v for k, v in o.items() if k != "positions"}
    for k in ("question", "enonce", "note"):
        if k in b: res[k] = b[k]
    dec = {}
    for c, d in o.get("positions", {}).items():
        p = pos.get((qid, c))
        if p is None:  # position retirée : la décision est gardée, avec l'empreinte de la version archivée si elle est connue
            a = arch.get((qid, c))
            dec[c] = {**d, "empreinte": empreinte(a)} if a and "empreinte" not in d else d; n["sans_position"] += 1; continue
        if ("empreinte" in d and d["empreinte"] != empreinte(p)) or ("empreinte" not in d and p["source"].get("consulte", "") >= ex_old):
            n["perimees"] += 1; continue
        dec[c] = {**d, "empreinte": empreinte(p)}; n["anciennes"] += 1
    for c, d in (b.get("positions") or {}).items():
        if not d or not d.get("statut"): continue
        x = {"statut": d["statut"], **({"score": d["score"]} if d["statut"] == "corrige" and "score" in d else {}), **({"note": d["note"]} if d.get("note") else {})}
        p = pos.get((qid, c)); a = p or arch.get((qid, c))
        if a is not None: x["empreinte"] = empreinte(a)
        if c in dec: n["sans_position" if p is None else "anciennes"] -= 1
        dec[c] = x; n["base"] += 1
    res["positions"] = dec
    if res.get("question") or dec: out["questions"][qid] = res
print(f'décisions : {n["base"]} de la base, {n["anciennes"]} reprises de l\'export précédent, {n["perimees"]} abandonnées '
      f'(la position a changé), {n["sans_position"]} sur des positions retirées (conservées) ; export du {out["exporte_le"]}')
if not dry:
    json.dump(out, open(relf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
