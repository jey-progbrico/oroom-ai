"""Calculs exacts pour l'agent : l'IA comprend la demande, le PROGRAMME calcule.

Une IA locale « devine » les résultats (jour de la semaine d'une date, nombre de jours, total d'une liste, pourcentage…)
et se trompe souvent sans le dire. Ici, elle écrit une simple expression (syntaxe Python) et Oroom la calcule exactement.

Sécurité : seule une EXPRESSION est acceptée (pas d'import, pas de fichier, pas d'accès système) ; seules les fonctions
listées ci-dessous existent ; les nombres et les listes géants sont refusés, le calcul est arrêté au bout de quelques secondes.
"""
import ast
import math
import re
import statistics
import threading
from datetime import date, datetime, time, timedelta

JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
TAILLE_MAX = 100_000          # éléments d'une liste / d'un range, caractères d'un texte
DELAI_S = 5
ETAPES_MAX = 2_000_000


def _date(x):
    """Accepte une date, un datetime, ou un texte « 2026-12-02 », « 02/12/2026 », « 2 décembre 2026 »."""
    if isinstance(x, datetime):
        return x
    if isinstance(x, date):
        return x
    t = str(x).strip().lower()
    for f in ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%d/%m/%y"):
        try:
            d = datetime.strptime(t, f)
            return d if "%H" in f else d.date()
        except ValueError:
            pass
    m = re.match(r"(?:\w+\s+)?(\d{1,2})(?:er)?\s+([a-zéû]+)\s+(\d{4})", t)
    if m and m.group(2) in MOIS:
        return date(int(m.group(3)), MOIS.index(m.group(2)) + 1, int(m.group(1)))
    raise ValueError(f"date non comprise : {x!r} (écris-la AAAA-MM-JJ)")


def date_fr(x, avec_heure=None):
    """« mercredi 2 décembre 2026 » (et « à 08h30 » si c'est un datetime)."""
    d = _date(x)
    texte = f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]} {d.year}"
    if isinstance(d, datetime) and avec_heure is not False:
        texte += f" à {d.hour:02d}h{d.minute:02d}"
    return texte


def jour_semaine(x):
    return JOURS[_date(x).weekday()]


def jours_entre(a, b):
    """Nombre de jours de a à b (positif si b est après a)."""
    da, db = _date(a), _date(b)
    da = da.date() if isinstance(da, datetime) else da
    db = db.date() if isinstance(db, datetime) else db
    return (db - da).days


def ajouter_jours(x, n):
    return _date(x) + timedelta(days=n)


def jours_ouvres_entre(a, b):
    """Jours du lundi au vendredi entre a (compris) et b (non compris)."""
    da, n = _date(a), jours_entre(a, b)
    da = da.date() if isinstance(da, datetime) else da
    return sum(1 for i in range(max(0, n)) if (da + timedelta(days=i)).weekday() < 5)


def _jours(jours):
    if not jours or str(jours).strip().lower() in ("tous", "tous les jours", "chaque jour", "quotidien"):
        return set(range(7))
    noms = [j for j in re.split(r"[,;/\s]+", str(jours).lower()) if j and j not in ("et", "le", "les")]
    res = set()
    for j in noms:
        k = next((i for i, n in enumerate(JOURS) if n.startswith(j[:3])), None)
        if k is None:
            raise ValueError(f"jour inconnu : {j!r}")
        res.add(k)
    return res


def _heure(h):
    m = re.fullmatch(r"\s*(\d{1,2})\s*(?:[h:]\s*(\d{0,2}))?\s*", str(h).lower())
    if not m:
        raise ValueError(f"heure non comprise : {h!r} (écris-la HH:MM)")
    return time(int(m.group(1)), int(m.group(2) or 0))


def creneaux(debut, jours="tous", heure="09:00", nombre=10, sauf=None):
    """Les `nombre` prochains créneaux à partir de `debut` (compris), les `jours` choisis (« mardi, jeudi », « tous »),
    à `heure` (« 08:30 », ou plusieurs : « 08:30, 18:00 »). `sauf` : dates à sauter (« 2026-12-25, 2027-01-01 »)."""
    d = _date(debut)
    d = d.date() if isinstance(d, datetime) else d
    choisis = _jours(jours)
    heures = sorted(_heure(h) for h in re.split(r"[,;]+|\s+et\s+", str(heure)) if h.strip())
    exclus = {(_date(x) if not isinstance(_date(x), datetime) else _date(x).date())
              for x in re.split(r"[,;]+", str(sauf or "")) if x.strip()}
    nombre = int(nombre)
    if not 0 < nombre <= 1000:
        raise ValueError("nombre de créneaux : entre 1 et 1000")
    res = []
    for i in range(3700):
        jour = d + timedelta(days=i)
        if jour.weekday() in choisis and jour not in exclus:
            for h in heures:
                res.append(datetime.combine(jour, h))
                if len(res) == nombre:
                    return res
    return res


def semaine(x, depuis=None):
    """Numéro de semaine : ISO (du calendrier), ou « semaine 1, 2… » à partir de la date `depuis`."""
    d = _date(x)
    d = d.date() if isinstance(d, datetime) else d
    if depuis is None:
        return d.isocalendar()[1]
    a = _date(depuis)
    a = a.date() if isinstance(a, datetime) else a
    return ((d - timedelta(days=d.weekday())) - (a - timedelta(days=a.weekday()))).days // 7 + 1


def _borne(n):
    if isinstance(n, (list, tuple, str, set, dict)) and len(n) > TAILLE_MAX:
        raise ValueError("résultat trop grand")
    if isinstance(n, int) and abs(n) > 10 ** 300:
        raise ValueError("nombre trop grand")
    return n


def _puissance(a, b):
    if isinstance(b, (int, float)) and abs(b) > 1000:
        raise ValueError("puissance trop grande")
    return _borne(a ** b)


def _fois(a, b):
    for x, y in ((a, b), (b, a)):
        if isinstance(x, (str, list, tuple)) and isinstance(y, int) and len(x) * y > TAILLE_MAX:
            raise ValueError("résultat trop grand")
    return _borne(a * b)


def _range(*a):
    r = range(*a)
    if len(r) > TAILLE_MAX:
        raise ValueError("range trop grand")
    return r


FONCTIONS = {
    # dates
    "date": date, "datetime": datetime, "timedelta": timedelta, "aujourd_hui": lambda: date.today(), "maintenant": lambda: datetime.now().replace(second=0, microsecond=0),
    "date_fr": date_fr, "jour_semaine": jour_semaine, "jours_entre": jours_entre, "ajouter_jours": ajouter_jours,
    "jours_ouvres_entre": jours_ouvres_entre, "creneaux": creneaux, "semaine": semaine, "lire_date": _date,
    # nombres et listes
    "abs": abs, "round": round, "min": min, "max": max, "sum": sum, "len": len, "sorted": sorted, "range": _range,
    "int": int, "float": float, "str": str, "list": list, "dict": dict, "set": set, "tuple": tuple, "enumerate": enumerate,
    "zip": zip, "reversed": reversed, "any": any, "all": all, "bool": bool,
    "moyenne": statistics.mean, "mediane": statistics.median,
    "sqrt": math.sqrt, "floor": math.floor, "ceil": math.ceil, "pi": math.pi, "log": math.log, "exp": math.exp,
    "True": True, "False": False, "None": None,
}
ATTRIBUTS = {"year", "month", "day", "hour", "minute", "second", "weekday", "isoweekday", "isoformat", "strftime", "days",
             "seconds", "total_seconds", "date", "replace", "isocalendar",
             "upper", "lower", "strip", "split", "join", "startswith", "endswith", "count", "replace", "title", "zfill",
             "keys", "values", "items", "get", "index"}
NOEUDS = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.BoolOp, ast.Compare, ast.IfExp, ast.Call, ast.Constant, ast.Name,
          ast.Load, ast.Attribute, ast.List, ast.Tuple, ast.Dict, ast.Set, ast.Subscript, ast.Slice, ast.ListComp,
          ast.GeneratorExp, ast.SetComp, ast.DictComp, ast.comprehension, ast.keyword, ast.Store, ast.JoinedStr,
          ast.FormattedValue, ast.operator, ast.unaryop, ast.boolop, ast.cmpop, ast.expr_context)


class _Garde(ast.NodeTransformer):
    """Puissances et multiplications passent par des fonctions qui refusent les résultats géants."""

    def visit_comprehension(self, n):
        self.generic_visit(n)
        n.iter = ast.copy_location(ast.Call(ast.Name("__compte", ast.Load()), [n.iter], []), n.iter)
        return n

    def visit_BinOp(self, n):
        self.generic_visit(n)
        if isinstance(n.op, (ast.Pow, ast.Mult)):
            f = "__puissance" if isinstance(n.op, ast.Pow) else "__fois"
            return ast.copy_location(ast.Call(ast.Name(f, ast.Load()), [n.left, n.right], []), n)
        return n


def evaluer(expression):
    """Calcule l'expression ; renvoie la valeur Python (ou lève ValueError avec un message clair)."""
    texte = str(expression).strip()
    if len(texte) > 4000:
        raise ValueError("expression trop longue")
    try:
        arbre = ast.parse(texte, mode="eval")
    except SyntaxError as e:
        raise ValueError(f"expression mal écrite ({e.msg}) — une seule expression, syntaxe Python") from None
    for n in ast.walk(arbre):
        if not isinstance(n, NOEUDS):
            raise ValueError(f"interdit ici : {type(n).__name__} (une seule expression, sans import ni affectation)")
        if isinstance(n, ast.Attribute) and (n.attr.startswith("_") or n.attr not in ATTRIBUTS):
            raise ValueError(f"interdit ici : .{n.attr}")
        if isinstance(n, ast.Name) and n.id.startswith("_"):
            raise ValueError(f"interdit ici : {n.id}")
    arbre = ast.fix_missing_locations(_Garde().visit(arbre))
    code = compile(arbre, "<calcul>", "eval")
    pas = [0]

    def compte(iterable):                   # boucles imbriquées géantes : arrêtées au lieu de bloquer le PC
        for x in iterable:
            pas[0] += 1
            if pas[0] > ETAPES_MAX:
                raise ValueError("calcul trop long (trop d'étapes)")
            yield x

    noms = {**FONCTIONS, "__puissance": _puissance, "__fois": _fois, "__compte": compte}
    res, err = [], []

    def calcule():
        try:
            res.append(eval(code, {"__builtins__": {}, **noms}))      # noqa: S307 — expression vérifiée ci-dessus
        except Exception as e:
            err.append(e)

    t = threading.Thread(target=calcule, daemon=True)
    t.start()
    t.join(DELAI_S)
    if t.is_alive():
        raise ValueError(f"calcul trop long (plus de {DELAI_S} s)")
    if err:
        e = err[0]
        raise ValueError(f"{e.__class__.__name__} : {e}")
    return _borne(res[0]) if not hasattr(res[0], "__next__") else list(res[0])[:TAILLE_MAX]


def joli(v):
    """Résultat lisible : dates en français, listes une par ligne."""
    if isinstance(v, (date, datetime)):
        return f"{date_fr(v)} ({v.isoformat(sep=' ', timespec='minutes') if isinstance(v, datetime) else v.isoformat()})"
    if isinstance(v, timedelta):
        return f"{v.days} jour(s)" + (f" et {v.seconds // 3600} h {v.seconds % 3600 // 60} min" if v.seconds else "")
    if isinstance(v, float):
        return f"{v:.10g}"
    if isinstance(v, (list, tuple, range)) and len(v) and len(v) <= 1000:
        return "\n".join(f"{i + 1}. {joli(x)}" for i, x in enumerate(v))
    return str(v)


def calculer(expression):
    try:
        return joli(evaluer(expression))[:6000]
    except ValueError as e:
        return f"ERREUR de calcul : {e}"
