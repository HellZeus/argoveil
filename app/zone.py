"""Argoveil réduit : l'icône près de l'horloge, et la question posée la première fois que la fenêtre est fermée. Tout vient de Windows, rien à installer.

  python zone.py test     contrôle sans rien afficher à l'écran, sauf l'icône pendant une seconde"""
import ctypes
import sys
import time
from ctypes import wintypes as w
from pathlib import Path

ICI = Path(__file__).resolve().parent
RAPPEL = 0x8001             # message que l'icône envoie à notre fenêtre invisible (WM_APP + 1)
OUVRIR, QUITTER = 1, 2      # choix du menu
CLIC, CLAVIER, MENU = 0x400, 0x401, 0x7B  # NIN_SELECT, NIN_KEYSELECT, WM_CONTEXTMENU
TEXTES = {
    "fr": {"ouvrir": "Ouvrir Argoveil", "quitter": "Fermer Argoveil", "question": "Que faire quand tu fermes la fenêtre ?",
           "detail": "Réduit, Argoveil continue de travailler. Son icône est près de l'horloge, parfois cachée sous la petite flèche ^ : un clic rouvre la fenêtre.\n\nTon choix est gardé. Tu peux le changer dans Réglages, « Langue et mises à jour ».",
           "reduire": "Réduire et continuer à travailler", "fermer": "Fermer Argoveil complètement",
           "demarrage": "Ouvrir aussi Argoveil, réduit, quand Windows démarre"},
    "en": {"ouvrir": "Open Argoveil", "quitter": "Close Argoveil", "question": "What should happen when you close the window?",
           "detail": "When minimized, Argoveil keeps working. Its icon is near the clock, sometimes hidden under the small ^ arrow: one click reopens the window.\n\nYour choice is remembered. You can change it in Settings, “Language and updates”.",
           "reduire": "Minimize and keep working", "fermer": "Close Argoveil completely",
           "demarrage": "Also open Argoveil, minimized, when Windows starts"}}
RAPPEL_DIALOGUE = ctypes.WINFUNCTYPE(ctypes.c_long, w.HWND, w.UINT, w.WPARAM, w.LPARAM, ctypes.c_ssize_t)
PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class Classe(ctypes.Structure):
    _fields_ = [("style", w.UINT), ("proc", PROC), ("c1", ctypes.c_int), ("c2", ctypes.c_int), ("module", w.HINSTANCE), ("icone", w.HICON),
                ("curseur", w.HANDLE), ("fond", w.HBRUSH), ("menu", w.LPCWSTR), ("nom", w.LPCWSTR)]


class Icone(ctypes.Structure):  # NOTIFYICONDATAW
    _fields_ = [("taille", w.DWORD), ("fenetre", w.HWND), ("id", w.UINT), ("drapeaux", w.UINT), ("message", w.UINT), ("icone", w.HICON), ("bulle", w.WCHAR * 128),
                ("etat", w.DWORD), ("masque", w.DWORD), ("info", w.WCHAR * 256), ("version", w.UINT), ("titre", w.WCHAR * 64), ("info_drapeaux", w.DWORD),
                ("guid", ctypes.c_byte * 16), ("grande", w.HICON)]


class Bouton(ctypes.Structure):
    _pack_, _layout_ = 1, "ms"
    _fields_ = [("id", ctypes.c_int), ("texte", w.LPCWSTR)]


class Dialogue(ctypes.Structure):  # TASKDIALOGCONFIG
    _pack_, _layout_ = 1, "ms"
    _fields_ = [("taille", w.UINT), ("parent", w.HWND), ("module", w.HINSTANCE), ("drapeaux", w.UINT), ("communs", w.UINT), ("titre", w.LPCWSTR), ("icone", ctypes.c_void_p),
                ("question", w.LPCWSTR), ("detail", w.LPCWSTR), ("n_boutons", w.UINT), ("boutons", ctypes.POINTER(Bouton)), ("defaut", ctypes.c_int), ("n_radios", w.UINT),
                ("radios", ctypes.c_void_p), ("radio_defaut", ctypes.c_int), ("case", w.LPCWSTR), ("plus", w.LPCWSTR), ("plus_ouvrir", w.LPCWSTR), ("plus_fermer", w.LPCWSTR),
                ("icone_pied", ctypes.c_void_p), ("pied", w.LPCWSTR), ("rappel", ctypes.c_void_p), ("donnee", ctypes.c_void_p), ("largeur", w.UINT)]


def _user32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    for nom, args, rend in (("DefWindowProcW", [w.HWND, w.UINT, w.WPARAM, w.LPARAM], ctypes.c_ssize_t), ("RegisterClassW", [ctypes.POINTER(Classe)], w.ATOM),
                            ("CreateWindowExW", [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *[ctypes.c_int] * 4, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID], w.HWND),
                            ("LoadImageW", [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT], w.HANDLE), ("LoadIconW", [w.HINSTANCE, ctypes.c_void_p], w.HICON),
                            ("CreatePopupMenu", [], w.HMENU), ("AppendMenuW", [w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR], w.BOOL), ("DestroyMenu", [w.HMENU], w.BOOL),
                            ("TrackPopupMenu", [w.HMENU, w.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.HWND, w.LPVOID], ctypes.c_int),
                            ("SetForegroundWindow", [w.HWND], w.BOOL), ("SetWindowPos", [w.HWND, w.HWND, *[ctypes.c_int] * 4, w.UINT], w.BOOL), ("PostMessageW", [w.HWND, w.UINT, w.WPARAM, w.LPARAM], w.BOOL), ("DestroyWindow", [w.HWND], w.BOOL),
                            ("DestroyIcon", [w.HICON], w.BOOL), ("SetTimer", [w.HWND, ctypes.c_size_t, w.UINT, ctypes.c_void_p], ctypes.c_size_t), ("UnregisterClassW", [w.LPCWSTR, w.HINSTANCE], w.BOOL)):
        f = getattr(u, nom)
        f.argtypes, f.restype = args, rend
    return u


def demander(langue="fr", demarrage=True):
    """(choix, démarrage) : « reduire », « fermer », ou "" si la personne n'a pas choisi (croix, Échap) ou si Windows refuse la question ;
    et la case « quand Windows démarre », montrée seulement si « demarrage »."""
    u = _user32()

    def devant(h, message, a, b, c):  # Argoveil n'est plus au premier plan : sans cela, la question peut s'ouvrir derrière une autre fenêtre et attendre sans fin
        if message == 0:  # TDN_CREATED
            u.SetWindowPos(h, -1, 0, 0, 0, 0, 0x1 | 0x2)
            u.SetForegroundWindow(h)
        return 0
    rappel = RAPPEL_DIALOGUE(devant)  # gardé vivant tant que la question est à l'écran
    x = TEXTES.get(langue, TEXTES["fr"])
    boutons = (Bouton * 2)(Bouton(101, x["reduire"]), Bouton(102, x["fermer"]))
    # 0x18 : boutons en grandes lignes cliquables, Échap permis
    d = Dialogue(taille=ctypes.sizeof(Dialogue), drapeaux=0x10 | 0x8, rappel=ctypes.cast(rappel, ctypes.c_void_p), titre="Argoveil", question=x["question"], detail=x["detail"], n_boutons=2, boutons=boutons, defaut=101,
                  case=x["demarrage"] if demarrage else None)
    choix, coche = ctypes.c_int(), w.BOOL()
    try:
        if ctypes.WinDLL("comctl32").TaskDialogIndirect(ctypes.byref(d), ctypes.byref(choix), None, ctypes.byref(coche)):
            return "", False
    except (OSError, AttributeError):
        return "", False
    choix = {101: "reduire", 102: "fermer"}.get(choix.value, "")
    return choix, bool(choix and coche.value)


def session_finit():
    """Windows s'éteint ou la session se ferme : la fenêtre a disparu sans que personne clique la croix."""
    return bool(ctypes.WinDLL("user32").GetSystemMetrics(0x2000))


def rester(ouvrir, tour, langue="fr", pas_ms=1000):
    """Garde l'icône près de l'horloge et rend la main quand « tour » (appelé chaque seconde) rend un mot, ou « quitter » choisi au menu.
    « ouvrir » : clic sur l'icône ou choix du menu. L'icône est toujours retirée avant de rendre la main."""
    x, u = TEXTES.get(langue, TEXTES["fr"]), _user32()
    shell, k = ctypes.WinDLL("shell32"), ctypes.WinDLL("kernel32")
    shell.Shell_NotifyIconW.argtypes, k.GetModuleHandleW.restype, k.GetModuleHandleW.argtypes = [w.DWORD, ctypes.POINTER(Icone)], w.HMODULE, [w.LPCWSTR]
    module, nom, fin = k.GetModuleHandleW(None), f"ArgoveilReduit{time.monotonic_ns()}", []
    refaite = u.RegisterWindowMessageW("TaskbarCreated")  # l'Explorateur a redémarré : il a oublié toutes les icônes
    etat = {"posee": False, "menu": False}

    def poser():
        etat["posee"] = bool(shell.Shell_NotifyIconW(0, ctypes.byref(icone)))  # refusé si la barre des tâches n'est pas encore prête : retenté à la seconde suivante
        if etat["posee"]:
            icone.version = 4
            shell.Shell_NotifyIconW(4, ctypes.byref(icone))

    def menu(h):
        m, p = u.CreatePopupMenu(), w.POINT()
        u.AppendMenuW(m, 0, OUVRIR, x["ouvrir"])
        u.AppendMenuW(m, 0, QUITTER, x["quitter"])
        u.GetCursorPos(ctypes.byref(p))
        u.SetForegroundWindow(h)  # sans cela, le menu reste ouvert quand on clique ailleurs
        etat["menu"] = True
        choix = u.TrackPopupMenu(m, 0x100 | 0x2, p.x, p.y, 0, h, None)
        etat["menu"] = False
        u.DestroyMenu(m)
        if choix == OUVRIR:
            ouvrir()
        elif choix == QUITTER:
            fin.append("quitter")

    def recevoir(h, message, a, b):
        try:
            if message == RAPPEL and b & 0xFFFF in (CLIC, CLAVIER):
                ouvrir()
            elif message == RAPPEL and b & 0xFFFF == MENU and not etat["menu"]:
                menu(h)
            elif message == 0x113:  # une seconde de plus
                if not etat["posee"]:
                    poser()
                if mot := tour():
                    fin.append(mot)
                    u.EndMenu()  # menu encore ouvert : la boucle ne finirait pas, et l'icône resterait après l'arrêt
            elif message == refaite:
                poser()
            else:
                return u.DefWindowProcW(h, message, a, b)
        except Exception as e:  # noqa: BLE001 — une erreur ici serait avalée par Windows : l'icône resterait, sourde
            fin.append(f"erreur : {type(e).__name__}")
        return 0

    proc = PROC(recevoir)  # gardé vivant pendant toute la boucle
    u.RegisterClassW(ctypes.byref(Classe(proc=proc, module=module, nom=nom)))
    h = u.CreateWindowExW(0, nom, nom, 0, 0, 0, 0, 0, None, None, module, None)
    if not h:
        raise ctypes.WinError(ctypes.get_last_error())
    fichier = next((f for f in (ICI.parent / "argoveil.ico", ICI.parent / "installateur" / "argoveil.ico") if f.is_file()), None)
    dessin = u.LoadImageW(None, str(fichier), 1, u.GetSystemMetrics(49), u.GetSystemMetrics(50), 0x10) if fichier else None
    icone = Icone(taille=ctypes.sizeof(Icone), fenetre=h, id=1, drapeaux=0x1 | 0x2 | 0x4 | 0x80, message=RAPPEL, icone=dessin or u.LoadIconW(None, 32512), bulle="Argoveil")
    try:
        poser()
        u.SetTimer(h, 1, pas_ms, None)
        m = w.MSG()
        while not fin and u.GetMessageW(ctypes.byref(m), None, 0, 0) > 0:
            u.TranslateMessage(ctypes.byref(m))
            u.DispatchMessageW(ctypes.byref(m))
    finally:
        shell.Shell_NotifyIconW(2, ctypes.byref(icone))
        u.DestroyWindow(h)
        u.UnregisterClassW(nom, module)
        if dessin:
            u.DestroyIcon(dessin)
    return fin[0] if fin else "quitter"


def test():
    assert TEXTES["fr"].keys() == TEXTES["en"].keys()
    assert ctypes.sizeof(ctypes.c_void_p) != 8 or (ctypes.sizeof(Icone), ctypes.sizeof(Dialogue), ctypes.sizeof(Bouton)) == (976, 160, 12)  # tailles attendues par Windows 64 bits
    u, ouvertures, tours = _user32(), [], []
    u.FindWindowExW.argtypes, u.FindWindowExW.restype = [w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR], w.HWND
    fenetre = []

    def tour():
        tours.append(1)
        if len(tours) == 1:  # la fenêtre invisible reçoit un clic comme si Windows l'envoyait
            u.EnumThreadWindows(ctypes.WinDLL("kernel32").GetCurrentThreadId(), ENUM(lambda h, _: fenetre.append(h) or True), 0)
            for h in fenetre:
                u.PostMessageW(h, RAPPEL, 0, CLIC)
        return "rouverte" if ouvertures else "trop long" if len(tours) > 50 else ""
    ENUM = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    assert rester(lambda: ouvertures.append(1), tour, pas_ms=20) == "rouverte" and len(ouvertures) == 1

    def panne():
        raise ValueError("x")
    assert rester(lambda: None, panne, pas_ms=20) == "erreur : ValueError"  # jamais une icône sourde
    assert rester(lambda: None, lambda: "arret", "en", pas_ms=20) == "arret" and not session_finit()
    print("test ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
