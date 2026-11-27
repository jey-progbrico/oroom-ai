"""Terminal intégré : un vrai PowerShell (ConPTY de Windows via pywinpty), affiché par xterm.js sous la colonne du milieu.

- Ouverture dans un dossier autorisé (celui du fichier ouvert, sinon Brouillons) ;
- la sortie est envoyée au fil de l'eau à la page, ce que l'on tape est renvoyé au PowerShell ;
- chaque terminal est rattaché au « job » Windows d'Oroom : il s'arrête avec lui.
"""
import ctypes
import threading
import time
import uuid

try:
    from winpty import PtyProcess
except ImportError:          # composant absent : le menu propose alors un terminal dans une fenêtre séparée
    PtyProcess = None

SESSIONS = {}
_VERROU = threading.Lock()


class Session:
    def __init__(self, dossier, colonnes, lignes, job=None):
        self.id = uuid.uuid4().hex[:10]
        self.dossier = str(dossier)
        self.pty = PtyProcess.spawn("powershell.exe -NoLogo", cwd=self.dossier, dimensions=(lignes, colonnes))
        self.tampon = []          # sortie pas encore envoyée
        self.signal = threading.Condition()
        self.fini = False
        if job:
            _rattacher(job, self.pty.pid)
        threading.Thread(target=self._lire, daemon=True).start()

    def _lire(self):
        while True:
            try:
                morceau = self.pty.read(4096)
            except EOFError:
                break
            except Exception:
                if not self.pty.isalive():
                    break
                time.sleep(0.05)
                continue
            if morceau:
                with self.signal:
                    self.tampon.append(morceau)
                    self.signal.notify_all()
        with self.signal:
            self.fini = True
            self.signal.notify_all()

    def attendre_sortie(self, delai=25):
        """Renvoie ce qui est arrivé (ou "" après `delai` secondes, pour garder la connexion vivante)."""
        with self.signal:
            if not self.tampon and not self.fini:
                self.signal.wait(delai)
            sortie, self.tampon = "".join(self.tampon), []
            return sortie

    def ecrire(self, texte):
        self.pty.write(texte)

    def taille(self, colonnes, lignes):
        self.pty.setwinsize(max(5, int(lignes)), max(20, int(colonnes)))

    def fermer(self):
        try:
            self.pty.terminate(force=True)
        except Exception:
            pass


def _rattacher(job, pid):
    """Rattache le PowerShell au job « s'arrête avec Oroom »."""
    try:
        k32 = ctypes.WinDLL("kernel32")
        h = k32.OpenProcess(0x0101, False, pid)   # PROCESS_TERMINATE | PROCESS_SET_QUOTA
        if h:
            k32.AssignProcessToJobObject(job.poignee, h)
            k32.CloseHandle(h)
    except Exception:
        pass


def disponible():
    return PtyProcess is not None


def ouvrir(dossier, colonnes=100, lignes=24, job=None):
    if not disponible():
        raise RuntimeError("composant pywinpty absent")
    s = Session(dossier, colonnes, lignes, job)
    with _VERROU:
        SESSIONS[s.id] = s
    return s


def session(ident):
    s = SESSIONS.get(ident)
    if not s:
        raise KeyError("terminal fermé")
    return s


def fermer(ident):
    with _VERROU:
        s = SESSIONS.pop(ident, None)
    if s:
        s.fermer()
