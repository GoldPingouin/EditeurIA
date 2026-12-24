"""Éditeur de code avec IA locale (Ollama). Aucune bibliothèque à installer."""
import base64, builtins, codecs, json, keyword, os, queue, re, shutil, subprocess, sys, tempfile, threading, webbrowser, zipfile
from pathlib import Path
import tkinter as tk
import urllib.request
from tkinter import ttk, filedialog, messagebox

OLLAMA = "http://127.0.0.1:11434"
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def trouver_python():
    # dans un .exe, sys.executable est l'éditeur lui-même : il faut le Python du PC
    if not getattr(sys, "frozen", False):
        return sys.executable
    if os.name != "nt":
        return shutil.which("python3") or "python3"
    p = shutil.which("python")
    if p and "WindowsApps" not in p:
        return p
    return shutil.which("py") or "python"


if os.name != "nt" and getattr(sys, "frozen", False):
    # ne pas transmettre les bibliothèques de l'exécutable aux programmes lancés
    ancien = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    os.environ.pop("LD_LIBRARY_PATH", None)
    if ancien:
        os.environ["LD_LIBRARY_PATH"] = ancien
    os.environ.pop("TCL_LIBRARY", None)
    os.environ.pop("TK_LIBRARY", None)
if sys.platform == "darwin":   # une application Mac a un PATH très réduit
    os.environ["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + os.environ.get("PATH", "")


PYTHON = trouver_python()
PROFIL = Path.home() / "mon_profil_ia.txt"
MODELE_PROFIL = """Réponds toujours en français, avec des commentaires en français dans le code.

Mon niveau :
Mon matériel et mes outils :
Mes projets :
Ce que je ne veux pas :
"""
BG, BG2, FG, ACC = "#1e1e1e", "#252526", "#d4d4d4", "#264f78"
MONO = ("Consolas", 11)
SYSTEM = ("Tu es un assistant de programmation. Quand on te demande d'écrire ou de "
          "modifier du code, réponds UNIQUEMENT avec le code, sans Markdown ni explication.")
COULEURS = {"num": "#b5cea8", "kw": "#569cd6", "bi": "#dcdcaa", "str": "#ce9178", "com": "#6a9955"}
DIESE, SLASH, TIRETS = r"#.*", r"//.*|/\*[\s\S]*?\*/", r"--.*"
C = ("auto bool break case char class const continue default delete do double else enum extern false float "
     "for if include int long namespace new nullptr private protected public return short signed sizeof "
     "static struct switch template this throw true try catch typedef union unsigned using virtual void while")
JS = ("async await break case catch class const continue default else export extends false finally for from "
      "function if import in interface let new null of return switch this throw true try type typeof "
      "undefined var while yield")
JAVA = C + " abstract extends final implements import interface package string String var async await"
PY = " ".join(keyword.kwlist)
# nom : (extensions, mots-clés, commentaires)
LANGAGES = {
    "Python": ("py pyw", PY, DIESE),
    "MicroPython (Pico)": ("py", PY, DIESE),
    "C": ("c h", C, SLASH),
    "C++": ("cpp cc cxx hpp ino", C, SLASH),
    "C#": ("cs", JAVA, SLASH),
    "Java": ("java", JAVA, SLASH),
    "HTML": ("html htm xml svg", "", r"<!--[\s\S]*?-->"),
    "CSS": ("css", "important media import", r"/\*[\s\S]*?\*/"),
    "JavaScript": ("js mjs jsx", JS, SLASH),
    "TypeScript": ("ts tsx", JS, SLASH),
    "PHP": ("php", JS + " echo elseif foreach", SLASH + "|" + DIESE),
    "Go": ("go", "break case chan const continue defer else for func go if import interface map package range return select struct switch type var", SLASH),
    "Rust": ("rs", "as break const continue crate else enum fn for if impl in let loop match mod move mut pub ref return self static struct trait type unsafe use where while true false", SLASH),
    "Ruby": ("rb", "begin class def do else elsif end if module nil require return self then true false unless while yield", DIESE),
    "Lua": ("lua", "and break do else elseif end false for function if in local nil not or repeat return then true until while", TIRETS),
    "SQL": ("sql", "select from where insert into values update set delete create table drop join left on group by order having limit and or not null as", TIRETS + "|" + SLASH),
    "Bash": ("sh", "if then else elif fi for while do done case esac function return in echo export local", DIESE),
    "PowerShell": ("ps1", "if else elseif foreach for while function param return switch try catch", DIESE),
    "Batch": ("bat cmd", "echo set if else for goto call exit pause off", r"(?im:^\s*(rem\b|::).*)"),
    "JSON / YAML": ("json yml yaml toml", "true false null", DIESE),
    "Texte": ("txt md", "", r"(?!)"),
}


def detecter(path, code):
    ext = Path(path).suffix[1:].lower()
    if ext == "py" and re.search(r"^\s*(from|import)\s+(machine|rp2|utime|network)\b", code, re.M):
        return "MicroPython (Pico)"
    return next((n for n, v in LANGAGES.items() if ext in v[0].split()), "Texte")


# outil manquant : identifiant winget (Windows)
OUTILS = {"gcc": "BrechtSanders.WinLibs.POSIX.UCRT", "g++": "BrechtSanders.WinLibs.POSIX.UCRT",
          "node": "OpenJS.NodeJS.LTS", "java": "EclipseAdoptium.Temurin.25.JDK", "go": "GoLang.Go",
          "dotnet": "Microsoft.DotNet.SDK.10", "rustc": "Rustlang.Rustup", "php": "PHP.PHP.8.4",
          "ruby": "RubyInstallerTeam.Ruby.3.4", "lua": "DEVCOM.Lua"}


def actualiser_path():
    """Prend en compte les outils installés depuis l'ouverture de l'éditeur."""
    if os.name != "nt":
        return
    import winreg
    chemins = os.environ.get("PATH", "").split(os.pathsep)
    for racine, cle in [(winreg.HKEY_LOCAL_MACHINE,
                         r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                        (winreg.HKEY_CURRENT_USER, "Environment")]:
        try:
            with winreg.OpenKey(racine, cle) as k:
                valeur = winreg.QueryValueEx(k, "Path")[0]
        except OSError:
            continue
        for c in os.path.expandvars(valeur).split(os.pathsep):
            if c and c not in chemins:
                chemins.append(c)
    os.environ["PATH"] = os.pathsep.join(chemins)


def lire_texte(data):
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    if b"\0" in data[:8000]:
        return None
    return data.decode("utf-8", "replace")


def chaines(data):
    """Noms et textes lisibles cachés dans un fichier binaire."""
    a = [m.decode() for m in re.findall(rb"[\x20-\x7e]{4,}", data)]
    u = [m.decode("utf-16-le") for m in re.findall(rb"(?:[\x20-\x7e]\0){4,}", data)]
    return "\n".join(dict.fromkeys(a + u))


def extraire(chemin):
    ext = Path(chemin).suffix.lower()
    if ext == ".zip":
        with zipfile.ZipFile(chemin) as z:
            sortie = "Contenu de l'archive :\n" + "\n".join(z.namelist())
            for n in z.namelist():
                if len(sortie) > 200_000 or n.endswith("/"):
                    continue
                with z.open(n) as f:
                    texte = lire_texte(f.read(100_000))
                if texte:
                    sortie += f"\n\n--- {n} ---\n{texte}"
        return sortie
    outil = shutil.which("ilspycmd") or shutil.which(str(Path.home() / ".dotnet/tools/ilspycmd"))
    if ext == ".dll" and outil:
        r = subprocess.run([outil, chemin], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120,
                           creationflags=SANS_FENETRE)
        if r.returncode == 0:
            return "Code C# décompilé :\n" + r.stdout
    with open(chemin, "rb") as f:
        data = f.read(20_000_000)
    texte = lire_texte(data)
    if texte is None:
        return "Fichier binaire, textes lisibles seulement :\n" + chaines(data)
    if ext == ".obj":
        lignes = texte.splitlines()
        compte = {k: sum(l.startswith(k + " ") for l in lignes) for k in ("v", "vt", "vn", "f")}
        noms = [l for l in lignes if l.startswith(("o ", "g ", "mtllib", "usemtl"))]
        return f"Modèle 3D OBJ : {compte}\n" + "\n".join(dict.fromkeys(noms))
    return texte


def classes_demandees(texte, demande):
    """Blocs entiers des classes C# nommées dans la demande."""
    mots = {m.lower() for m in re.findall(r"\w+", demande)}
    blocs = []
    motif = r"(?m)^([ \t]*)(?:[\w]+ )*(?:class|struct|enum|interface) (\w+)"
    for m in re.finditer(motif, texte):
        if m[2].lower() in mots:
            fin = re.compile(r"(?m)^" + m[1] + r"\}").search(texte, m.end())
            espaces = re.findall(r"(?m)^namespace ([\w.]+)", texte[:m.start()])
            espace = espaces[-1] if espaces and m[1] else ""
            bloc = f"// namespace {espace}\n" + texte[m.start():fin.end() if fin else len(texte)]
            blocs.append((espace.lower() in mots, bloc))
    # celle du namespace demandé passe en premier
    return [b for _, b in sorted(blocs, key=lambda x: not x[0])]


def reduire(texte, demande, limite):
    if len(texte) <= limite:
        return texte
    blocs = classes_demandees(texte, demande)
    if blocs:
        return "\n\n".join(blocs)[:limite]
    # trop long : priorité aux lignes qui contiennent les mots de la demande
    mots = [m.lower() for m in re.findall(r"\w{4,}", demande)]
    trouvees = [l for l in texte.splitlines() if any(m in l.lower() for m in mots)]
    utile = "\n".join(trouvees)[:limite // 2]
    return f"{utile}\n...\n{texte[:limite - len(utile)]}\n[fichier tronqué]"


def zone(parent, **kw):
    return tk.Text(parent, bg=BG, fg=FG, insertbackground="white", selectbackground=ACC,
                   font=MONO, borderwidth=0, **kw)


class Onglet(ttk.Frame):
    def __init__(self, app, path=None, contenu=""):
        super().__init__(app.tabs)
        self.path = path
        self.lang = detecter(path, contenu) if path else "Python"
        self.nums = tk.Canvas(self, width=45, bg=BG2, highlightthickness=0)
        self.text = zone(self, wrap="none", undo=True)
        barre = ttk.Scrollbar(self, command=self.text.yview)
        self.text.config(yscrollcommand=lambda a, b: (barre.set(a, b), self.after_idle(self.numeros)))
        self.nums.pack(side="left", fill="y")
        barre.pack(side="right", fill="y")
        self.text.pack(fill="both", expand=True)
        for tag, couleur in COULEURS.items():
            self.text.tag_config(tag, foreground=couleur)
        self.text.tag_raise("sel")
        self.text.insert("1.0", contenu)
        self.text.edit_reset()
        self.text.edit_modified(False)
        self.text.bind("<KeyRelease>", lambda e: self.rafraichir())
        self.text.bind("<Key>", lambda e: "break" if app.cible is self else None)
        for seq in ("<<Paste>>", "<<Cut>>", "<<Undo>>", "<<Redo>>", "<<PasteSelection>>"):
            self.text.bind(seq, lambda e: "break" if app.cible is self else None)
        self.text.bind("<Return>", self.entree)
        self.text.bind("<Tab>", self.tab)
        self.text.bind("<<Modified>>", lambda e: app.titre(self))
        self.job = None
        self.rafraichir()

    def entree(self, e):
        if app.cible is self:
            return "break"
        ligne = self.text.get("insert linestart", "insert")
        indent = re.match(r"\s*", ligne).group()
        if ligne.rstrip().endswith((":", "{", "(", "[")):
            indent += "    "
        self.text.insert("insert", "\n" + indent)
        self.text.see("insert")
        return "break"

    def tab(self, e):
        if app.cible is not self:
            self.text.insert("insert", "    ")
        return "break"

    def rafraichir(self):
        if self.job:
            self.after_cancel(self.job)
        self.job = self.after(150, self.colorer)

    def colorer(self):
        code = self.text.get("1.0", "end-1c")
        for tag in COULEURS:
            self.text.tag_remove(tag, "1.0", "end")

        def poser(tag, m):
            self.text.tag_add(tag, f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        _, mots, com = LANGAGES[self.lang]
        chaine = r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
        if self.lang.startswith(("Python", "Micro")):
            chaine = r"\"\"\"[\s\S]*?\"\"\"|" + "'" * 3 + r"[\s\S]*?" + "'" * 3 + "|" + chaine
        elif self.lang == "HTML":
            chaine = r"(?<==)(?:\"[^\"]*\"|'[^']*')"
        autres = [("num", r"\b\d+(?:\.\d+)?\b")]
        if mots:
            autres.append(("kw", r"\b(?:%s)\b" % "|".join(mots.split())))
        if self.lang == "HTML":
            autres.append(("kw", r"</?[\w!-]+|/?>"))
        else:
            autres.append(("bi", r"\b[A-Za-z_]\w*(?=\()"))
        for tag, motif in autres:
            for m in re.finditer(motif, code, re.I if self.lang in ("SQL", "Batch") else 0):
                poser(tag, m)
        # une seule passe : un # dans une chaîne n'est pas un commentaire
        for m in re.finditer(f"(?P<com>{com})|(?P<str>{chaine})", code):
            for tag in ("num", "kw", "bi"):
                self.text.tag_remove(tag, f"1.0+{m.start()}c", f"1.0+{m.end()}c")
            poser(m.lastgroup, m)
        self.numeros()

    def numeros(self):
        self.nums.delete("all")
        i = self.text.index("@0,0")
        while (info := self.text.dlineinfo(i)):
            self.nums.create_text(40, info[1], anchor="ne", text=i.split(".")[0],
                                  fill="#858585", font=MONO)
            i = self.text.index(f"{i}+1line")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Éditeur IA local")
        try:
            self.iconbitmap(default=str(Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "icone.ico"))
        except tk.TclError:
            pass
        self.geometry("1250x750")
        self.q = queue.Queue()
        self.cible = None      # onglet dans lequel l'IA écrit
        self.occupe = False
        self.stop = threading.Event()
        self.proc = None
        self.actif = self.arret = self.pico = False
        ttk.Style().theme_use("clam")

        haut = ttk.Frame(self)
        haut.pack(fill="x")
        for nom, cmd in [("Nouveau", self.nouveau), ("Ouvrir", self.ouvrir),
                         ("Enregistrer", self.sauver), ("Fermer l'onglet", self.fermer),
                         ("▶ Exécuter (F5)", self.executer), ("■ Arrêter le programme", self.tuer)]:
            ttk.Button(haut, text=nom, command=cmd).pack(side="left", padx=2, pady=3)

        ttk.Button(haut, text="Installer sur le Pico (main.py)", command=self.installer).pack(side="left", padx=2)
        ttk.Button(haut, text="Mon profil", command=self.profil).pack(side="left", padx=2)
        self.choix = ttk.Combobox(haut, state="readonly", values=list(LANGAGES), width=20)
        self.choix.pack(side="right", padx=5)
        self.choix.bind("<<ComboboxSelected>>", self.changer_langage)
        princ = ttk.PanedWindow(self, orient="horizontal")
        princ.pack(fill="both", expand=True)
        gauche = ttk.PanedWindow(princ, orient="vertical")
        ia = ttk.Frame(princ, width=380)
        princ.add(gauche, weight=3)
        princ.add(ia, weight=1)
        self.tabs = ttk.Notebook(gauche)
        bas = ttk.Frame(gauche)
        saisie = ttk.Frame(bas)
        saisie.pack(side="bottom", fill="x")
        ttk.Label(saisie, text="Ta réponse (puis Entrée) :").pack(side="left", padx=4)
        self.saisie = ttk.Entry(saisie)
        self.saisie.pack(side="left", fill="x", expand=True)
        self.saisie.bind("<Return>", self.envoyer)
        self.console = zone(bas, height=10)
        self.console.pack(fill="both", expand=True)
        gauche.add(self.tabs, weight=4)
        gauche.add(bas, weight=1)
        self.tabs.bind("<<NotebookTabChanged>>", lambda e: self.choix.set(self.onglet().lang))

        ttk.Label(ia, text="Modèle IA local").pack(anchor="w")
        self.modele = ttk.Combobox(ia, state="readonly")
        self.modele.pack(fill="x")
        ttk.Button(ia, text="Actualiser les modèles", command=self.modeles).pack(fill="x")
        self.chat = zone(ia, width=42, height=10, wrap="word")
        self.chat.insert("end", "Réponses de l'IA (lecture seule).\nÉcris ta demande dans le cadre bleu en haut.\n")
        self.chat.config(state="disabled")
        self.chat.bind("<Button-1>", lambda e: self.chat.focus_set())
        ttk.Label(ia, text="✎ ÉCRIS TA DEMANDE ICI :").pack(anchor="w")
        self.demande = zone(ia, width=42, height=4, wrap="word")
        self.demande.pack(fill="x")
        self.demande.config(highlightthickness=2, highlightbackground="#3794ff", highlightcolor="#3794ff")
        self.demande.focus_set()
        self.images, self.fichiers = [], []
        ligne = ttk.Frame(ia)
        ligne.pack(fill="x", pady=2)
        for nom, cmd in [("Joindre un fichier", self.joindre), ("Coller une capture", self.coller),
                         ("Retirer", self.retirer)]:
            ttk.Button(ligne, text=nom, command=cmd).pack(side="left", fill="x", expand=True)
        self.info_images = ttk.Label(ia, text="Rien de joint", wraplength=360)
        self.info_images.pack(anchor="w")
        for nom, mode in [("Écrire au curseur (Ctrl+Entrée)", "ecrire"),
                          ("Modifier la sélection / le fichier", "modifier"),
                          ("Corriger l'erreur de la console", "corriger"),
                          ("Question / explication", "question")]:
            ttk.Button(ia, text=nom, command=lambda m=mode: self.lancer_ia(m)).pack(fill="x")
        ttk.Button(ia, text="■ Stopper l'IA", command=self.stop.set).pack(fill="x", pady=4)
        self.chat.pack(fill="both", expand=True, pady=5)

        for seq, f in [("<Control-n>", self.nouveau), ("<Control-o>", self.ouvrir),
                       ("<Control-s>", self.sauver), ("<F5>", self.executer),
                       ("<Control-Return>", lambda: self.lancer_ia("ecrire"))]:
            self.bind_class("Text", seq, lambda e, f=f: (f(), "break")[1])
        self.protocol("WM_DELETE_WINDOW", self.quitter)
        self.after(30, self.pomper)

    # ---------- fichiers ----------
    def onglet(self):
        return self.nametowidget(self.tabs.select())

    def changer_langage(self, e=None):
        o = self.onglet()
        o.lang = self.choix.get()
        o.colorer()

    def nouveau(self, path=None, contenu=""):
        o = Onglet(self, path, contenu)
        self.tabs.add(o, text=os.path.basename(path) if path else "sans titre")
        self.tabs.select(o)
        o.text.focus()

    def titre(self, o):
        if str(o) in self.tabs.tabs():
            nom = os.path.basename(o.path) if o.path else "sans titre"
            self.tabs.tab(o, text=nom + (" ●" if o.text.edit_modified() else ""))

    def ouvrir(self):
        p = filedialog.askopenfilename()
        if p:
            try:
                with open(p, encoding="utf-8") as f:
                    self.nouveau(p, f.read())
            except (OSError, UnicodeError) as e:
                messagebox.showerror("Ouverture impossible", str(e))

    def sauver(self, o=None):
        o = o or self.onglet()
        p = o.path or filedialog.asksaveasfilename(defaultextension="." + LANGAGES[o.lang][0].split()[0])
        if not p:
            return False
        try:
            with open(p, "w", encoding="utf-8") as f:
                f.write(o.text.get("1.0", "end-1c"))
        except OSError as e:
            messagebox.showerror("Enregistrement impossible", str(e))
            return False
        if not o.path:
            o.lang = detecter(p, o.text.get("1.0", "end-1c"))
            self.choix.set(o.lang)
            o.rafraichir()
        o.path = p
        o.text.edit_modified(False)
        self.titre(o)
        return True

    def confirmer(self, o):
        if not o.text.edit_modified():
            return True
        self.tabs.select(o)
        r = messagebox.askyesnocancel("Non enregistré", "Enregistrer les modifications ?")
        return False if r is None else (self.sauver(o) if r else True)

    def fermer(self):
        o = self.onglet()
        if o is not self.cible and self.confirmer(o):
            self.tabs.forget(o)
            o.destroy()
            if not self.tabs.tabs():
                self.nouveau()

    def quitter(self):
        if all(self.confirmer(self.nametowidget(t)) for t in self.tabs.tabs()):
            self.stop.set()
            self.tuer()
            self.destroy()

    # ---------- exécution ----------
    def log(self, zone_, texte):
        etat = str(zone_.cget("state"))
        zone_.config(state="normal")
        zone_.insert("end", texte)
        zone_.see("end")
        zone_.config(state=etat)

    def commandes(self, lang, p):
        exe = str(Path(tempfile.gettempdir()) / (Path(p).stem + (".exe" if os.name == "nt" else ".out")))
        pico = [PYTHON, "-m", "mpremote"]
        return {
            "Python": [[PYTHON, "-u", p]],
            "MicroPython (Pico)": [pico + ["run", p]],
            "C": [["gcc", p, "-o", exe], [exe]],
            "C++": [["g++", p, "-o", exe], [exe]],
            "Rust": [["rustc", p, "-o", exe], [exe]],
            "Java": [["java", p]],
            "Go": [["go", "run", p]],
            "C#": [["dotnet", "run", "--file", p]],
            "JavaScript": [["node", p]],
            "TypeScript": [["node", p]],
            "PHP": [["php", p]],
            "Ruby": [["ruby", p]],
            "Lua": [["lua", p]],
            "Bash": [["bash", p]],
            "PowerShell": [["powershell", "-ExecutionPolicy", "Bypass", "-File", p]],
            "Batch": [["cmd", "/c", p]],
        }.get(lang)

    def lancer(self, cmds, dossier, temporaire=None):
        self.console.delete("1.0", "end")
        self.arret = False

        def travail():
            code = 0
            try:
                for cmd in cmds:
                    if self.arret:
                        break
                    self.proc = subprocess.Popen(
                        cmd, cwd=dossier, creationflags=SANS_FENETRE, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
                    # lecture par morceaux : la question d'un input() n'a pas de fin de ligne
                    decodeur = codecs.getincrementaldecoder("utf-8")("replace")
                    while True:
                        morceau = os.read(self.proc.stdout.fileno(), 4096)
                        texte = decodeur.decode(morceau, final=not morceau)
                        if texte:
                            self.q.put(("console", texte.replace("\r", "")))
                        if not morceau:
                            break
                    code = self.proc.wait()
                    if code:
                        break
                self.q.put(("console", f"\n[terminé, code {code}]\n"))
            except FileNotFoundError:
                self.q.put(("console", f"Outil introuvable : {cmd[0]}. Installe-le et ajoute-le au PATH.\n"))
            finally:
                if temporaire:
                    try:
                        os.remove(temporaire)
                    except OSError:
                        pass
                self.actif = False
        self.actif = True
        threading.Thread(target=travail, daemon=True).start()

    def envoyer(self, evenement=None):
        """Envoie la ligne tapée au programme en cours (pour input())."""
        if not (self.actif and self.proc and self.proc.poll() is None):
            return
        texte = self.saisie.get() + "\n"
        try:
            self.proc.stdin.write(texte)
            self.proc.stdin.flush()
        except (OSError, ValueError):
            return
        self.log(self.console, texte)
        self.saisie.delete(0, "end")

    def outil_pret(self, lang, outil):
        """Propose d'installer ce qui manque. Renvoie False si F5 doit attendre."""
        actualiser_path()
        if lang.startswith("Micro"):
            if subprocess.run([PYTHON, "-c", "import mpremote"], capture_output=True,
                              creationflags=SANS_FENETRE).returncode == 0:
                return True
            nom, cmd = "mpremote", [PYTHON, "-m", "pip", "install", "mpremote"]
        elif shutil.which(outil) or os.name != "nt" or outil not in OUTILS:
            return True
        else:
            nom = outil
            cmd = ["winget", "install", "-e", "--id", OUTILS[outil],
                   "--accept-source-agreements", "--accept-package-agreements"]
        if messagebox.askyesno("Outil manquant", f"Installer {nom} (connexion internet) ?"):
            self.pico = False
            self.lancer([cmd], None)
            self.log(self.console, "Installation en cours. Quand elle est terminée, refais F5.\n")
        return False

    def executer(self):
        if self.occupe or self.actif:
            return
        o = self.onglet()
        code = o.text.get("1.0", "end-1c")
        lang = o.lang
        if not o.path and lang == "Python":
            lang = detecter("x.py", code)
        cible = os.path.abspath(o.path) if o.path else None
        dossier = os.path.dirname(cible) if cible else tempfile.gettempdir()
        temporaire = None
        if not cible or o.text.edit_modified():
            # copie temporaire : ton fichier n'est pas modifié
            if lang == "HTML" and cible:
                base = f'<base href="{Path(dossier).as_uri()}/">'
                code, n = re.subn(r"(<head[^>]*>)", lambda m: m[1] + base, code, count=1, flags=re.I)
                code = code if n else base + code
            ext = "." + LANGAGES[lang][0].split()[0]
            # à côté de l'original pour que les imports et #include fonctionnent
            ou = tempfile.gettempdir() if lang == "HTML" else dossier
            try:
                try:
                    fd, cible = tempfile.mkstemp(ext, "_tmp_", ou)
                except OSError:
                    fd, cible = tempfile.mkstemp(ext, "_tmp_")
                with open(fd, "w", encoding="utf-8-sig" if ext == ".ps1" else "utf-8") as f:
                    f.write(code)
            except OSError as e:
                self.log(self.console, f"Copie temporaire impossible : {e}\n")
                return
            temporaire = cible
        if lang == "HTML":   # le navigateur lit le fichier après coup : on le garde
            webbrowser.open(Path(cible).as_uri())
            return
        cmds = self.commandes(lang, cible)
        if not cmds:
            self.log(self.console, f"Pas d'exécution prévue pour {lang}.\n")
            if temporaire:
                os.remove(temporaire)
            return
        if not self.outil_pret(lang, cmds[0][0]):
            if temporaire:
                os.remove(temporaire)
            return
        self.pico = lang.startswith("Micro")
        self.lancer(cmds, dossier, temporaire)

    def installer(self):
        o = self.onglet()
        if self.occupe or self.actif or not o.lang.startswith("Micro") or not self.sauver(o):
            self.log(self.console, "Choisis un fichier MicroPython, sans programme en cours.\n")
            return
        if messagebox.askyesno("Pico", "Remplacer main.py sur le Pico ?"):
            m = [PYTHON, "-m", "mpremote"]
            self.pico = False
            self.lancer([m + ["cp", os.path.abspath(o.path), ":main.py"], m + ["reset"]], None)

    def tuer(self):
        self.arret = True
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
            if self.pico:   # tuer mpremote ne suffit pas à arrêter la carte
                subprocess.Popen([PYTHON, "-m", "mpremote", "soft-reset"], creationflags=SANS_FENETRE)

    def profil(self):
        try:
            if not PROFIL.exists():
                PROFIL.write_text(MODELE_PROFIL, encoding="utf-8")
            for t in self.tabs.tabs():
                o = self.nametowidget(t)
                if o.path == str(PROFIL):
                    self.tabs.select(o)
                    return
            self.nouveau(str(PROFIL), PROFIL.read_text(encoding="utf-8"))
        except (OSError, UnicodeError) as e:
            messagebox.showerror("Profil", str(e))

    # ---------- images ----------
    def ajouter_image(self, chemin, nom):
        try:
            with open(chemin, "rb") as f:
                donnees = base64.b64encode(f.read()).decode()
        except OSError as e:
            self.log(self.chat, f"Image illisible : {e}\n")
            return
        self.images.append((nom, donnees))
        self.montrer_jointes()

    def montrer_jointes(self):
        noms = [n for n, _ in self.images + self.fichiers]
        self.info_images.config(text="Joint(s) : " + ", ".join(noms) if noms else "Rien de joint")

    def joindre(self):
        for p in filedialog.askopenfilenames():
            if p.lower().endswith((".png", ".jpg", ".jpeg")):
                self.ajouter_image(p, os.path.basename(p))
                continue
            try:
                self.fichiers.append((os.path.basename(p), extraire(p)))
                if p.lower().endswith(".dll"):
                    ok = self.fichiers[-1][1].startswith("Code C#")
                    self.log(self.chat, "DLL décompilé en C#.\n" if ok else
                             "DLL NON décompilé (ilspycmd absent ou en échec) : noms seulement.\n")
            except Exception as e:
                self.log(self.chat, f"Fichier illisible ({os.path.basename(p)}) : {e}\n")
        self.montrer_jointes()

    def coller(self):
        chemin = os.path.join(tempfile.gettempdir(), f"_capture_{os.getpid()}.png")
        script = ("Add-Type -AssemblyName System.Windows.Forms,System.Drawing;"
                  "$i=[System.Windows.Forms.Clipboard]::GetImage();"
                  "if($i){$i.Save($env:CAPTURE)}else{exit 1}")
        try:
            if os.name == "nt":
                subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script], check=True,
                               env={**os.environ, "CAPTURE": chemin}, timeout=20,
                               creationflags=SANS_FENETRE)
            elif sys.platform == "darwin":
                subprocess.run(["pngpaste", chemin], check=True, timeout=20)
            else:
                outil = (["wl-paste", "--type", "image/png"] if os.environ.get("WAYLAND_DISPLAY")
                         else ["xclip", "-selection", "clipboard", "-t", "image/png", "-o"])
                image = subprocess.run(outil, check=True, capture_output=True, timeout=20).stdout
                Path(chemin).write_bytes(image)
        except (OSError, subprocess.SubprocessError):
            self.log(self.chat, "Capture impossible : aucune image copiée, ou outil absent "
                                "(Linux : xclip ou wl-clipboard ; Mac : pngpaste).\n")
            return
        self.ajouter_image(chemin, f"capture {len(self.images) + 1}")
        os.remove(chemin)

    def retirer(self):
        self.images, self.fichiers = [], []
        self.montrer_jointes()

    def voit_les_images(self):
        try:
            req = urllib.request.Request(OLLAMA + "/api/show",
                                         json.dumps({"model": self.modele.get()}).encode(),
                                         {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as r:
                return "vision" in json.load(r).get("capabilities", [])
        except Exception:
            return False

    # ---------- IA ----------
    def modeles(self):
        try:
            with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=3) as r:
                noms = [m["name"] for m in json.load(r)["models"]]
        except Exception:
            noms = []
        noms.sort(key=lambda n: "coder" not in n)   # le modèle de code par défaut
        self.modele["values"] = noms
        if noms:
            self.modele.set(self.modele.get() if self.modele.get() in noms else noms[0])
        else:
            self.log(self.chat, "Aucun modèle trouvé. Installe Ollama puis : "
                                "ollama pull qwen2.5-coder:7b\n")

    def lancer_ia(self, mode):
        if self.occupe:
            return
        demande = self.demande.get("1.0", "end-1c").strip()
        if not self.modele.get() or (not demande and mode != "corriger"):
            self.log(self.chat, "Choisis un modèle et écris ta demande.\n")
            return
        if self.images and not self.voit_les_images():
            self.log(self.chat, "Ce modèle ne lit pas les images. Choisis-en un avec vision, "
                                "par exemple : ollama pull qwen3-vl:4b\n")
            return
        o = self.onglet()
        t = o.text
        code = t.get("1.0", "end-1c")
        sel = t.tag_ranges("sel")
        debut, fin = (str(sel[0]), str(sel[1])) if sel else ("1.0", "end-1c")
        self.mode, self.reponse, self.ancien = mode, "", ""
        entete = f"Langage : {o.lang}\n"
        prompt = f"Fichier actuel :\n{code}\n\n"
        if mode == "ecrire":
            avant, apres = t.get("1.0", "insert"), t.get("insert", "end-1c")
            prompt = (f"Code avant le curseur :\n{avant}\n<CURSEUR>\nCode après :\n{apres}\n\n"
                      f"Écris seulement le code à insérer à <CURSEUR> : {demande}")
            debut = t.index("insert")
        elif mode == "question":
            prompt += f"Sélection :\n{t.get(debut, fin) if sel else ''}\nQuestion : {demande}"
        else:
            if mode == "corriger":
                erreur = self.console.get("1.0", "end-1c")[-4000:]
                demande = f"Corrige cette erreur :\n{erreur}\n{demande}"
                debut, fin = "1.0", "end-1c"
            self.ancien = t.get(debut, fin)
            prompt += (f"Partie à remplacer :\n{self.ancien}\n\nConsigne : {demande}\n"
                       "Renvoie la partie remplacée en entier.")
        system = SYSTEM
        if mode == "question":
            system = "Tu es un assistant de programmation. Réponds en français, clairement."
        else:
            self.cible = o
            t.config(autoseparators=False)
            t.edit_separator()
            if mode != "ecrire":
                t.delete(debut, fin)
            t.mark_set("depart", debut)
            t.mark_gravity("depart", "left")
            t.mark_set("ia", debut)
        try:
            profil = PROFIL.read_text(encoding="utf-8").strip()[:4000]
        except (OSError, UnicodeError):
            profil = ""
        if profil:
            system += "\n\nProfil de l'utilisateur, à respecter :\n" + profil
        self.occupe = True
        self.stop.clear()
        self.log(self.chat, f"\n▶ {demande[:300]}\n")
        data = {"model": self.modele.get(), "prompt": entete + prompt, "system": system,
                "stream": True, "options": {"num_ctx": 8192, "temperature": 0.2}}
        if self.fichiers:
            part = 24000 // len(self.fichiers)
            data["options"]["num_ctx"] = 16384
            for n, c in self.fichiers:
                for b in classes_demandees(c, demande):
                    self.log(self.chat, f"Classe trouvée dans {n} ({len(b)} caractères)"
                                        f"{', coupée car trop longue' if len(b) > part else ''}.\n")
            joints = "".join(f"--- Fichier joint : {n} ---\n{reduire(c, demande, part)}\n\n"
                             for n, c in self.fichiers)
            data["prompt"] = joints + data["prompt"]
            for n, c in self.fichiers:
                if len(c) > part:
                    self.log(self.chat, f"{n} est trop long : seul un extrait est envoyé.\n")
            self.fichiers = []
            self.montrer_jointes()
        if self.images:
            data["images"] = [d for _, d in self.images]
            self.log(self.chat, f"({len(self.images)} image(s) envoyée(s))\n")
            self.images = []
            self.montrer_jointes()
        threading.Thread(target=self.generer, args=(data,), daemon=True).start()

    def generer(self, data):
        ok = False
        try:
            req = urllib.request.Request(OLLAMA + "/api/generate", json.dumps(data).encode(),
                                         {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=300) as r:
                for ligne in r:
                    if self.stop.is_set():
                        break
                    m = json.loads(ligne)
                    if "error" in m:
                        raise RuntimeError(m["error"])
                    self.q.put(("ia", m.get("response", "")))
                    if m.get("done"):
                        ok = m.get("done_reason") != "length"
        except Exception as e:
            self.q.put(("chat", f"\nErreur IA : {e}\n"))
        self.q.put(("fin", ok))

    def finir(self, ok):
        o, self.cible, self.occupe = self.cible, None, False
        if not o:
            return
        t = o.text
        bloc = re.search(r"```[^\n]*\n(.*?)(```|$)", self.reponse, re.S)
        propre = (bloc.group(1) if bloc else self.reponse).rstrip()
        if self.mode != "ecrire" and (not ok or not propre):
            propre = self.ancien
            self.log(self.chat, "Réponse incomplète : code d'origine restauré.\n")
        elif self.ancien.endswith("\n"):
            propre += "\n"
        t.delete("depart", "ia")
        t.insert("depart", propre)
        t.edit_separator()
        t.config(autoseparators=True)
        o.rafraichir()
        self.log(self.chat, "Terminé (Ctrl+Z pour annuler).\n")

    def pomper(self):
        for _ in range(200):
            if self.q.empty():
                break
            type_, val = self.q.get()
            if type_ == "console":
                self.log(self.console, val)
            elif type_ == "chat":
                self.log(self.chat, val)
            elif type_ == "fin":
                self.finir(val)
            elif self.cible:
                self.reponse += val
                self.cible.text.insert("ia", val)
                self.cible.text.see("ia")
                self.cible.rafraichir()
            else:
                self.log(self.chat, val)
        self.after(30, self.pomper)


if __name__ == "__main__":
    app = App()
    app.nouveau()
    app.demande.focus_set()
    app.modeles()
    app.mainloop()
