; Fabriqué par installateur\fabriquer.py (il donne Version, Source et Sortie). Installe pour la personne seule : aucun droit d'administrateur.
[Setup]
AppId={{6B0C1C5E-5C0B-4F0B-9E52-A7601A0F2D11}
AppName=Argoveil
AppVersion={#Version}
AppPublisher=Argoveil
DefaultDirName={localappdata}\Programs\Argoveil
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Sortie}
OutputBaseFilename=Argoveil-{#Version}
SetupIconFile=argoveil.ico
UninstallDisplayIcon={app}\argoveil.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern dark
CloseApplications=force
RestartApplications=no

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
fr.WelcomeLabel2=Argoveil regarde des tutoriels pour toi, vérifie ce qu'ils disent et range le tout dans ta base.%n%nCette version d'essai installe la fenêtre, la recherche et le connecteur pour ton IA.%n%nPas encore inclus : le moteur qui analyse les vidéos (YT2MD). Sans lui, aucune vidéo n'est analysée.
fr.FinishedLabel=Argoveil est installé. Ta base se trouve dans le dossier « donnees », à côté du logiciel. Une mise à jour ou une désinstallation n'y touche pas.

[Tasks]
Name: "bureau"; Description: "Mettre une icône sur le bureau"

[InstallDelete]
; les fichiers d'une ancienne version ne doivent pas rester mélangés aux nouveaux ; « donnees » n'est jamais touché
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\cycle"
Type: filesandordirs; Name: "{app}\moteur"
Type: filesandordirs; Name: "{app}\python"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "argoveil.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Argoveil"; Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\serveur.py"""; WorkingDir: "{app}"; IconFilename: "{app}\argoveil.ico"
Name: "{autodesktop}\Argoveil"; Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\serveur.py"""; WorkingDir: "{app}"; IconFilename: "{app}\argoveil.ico"; Tasks: bureau

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\serveur.py"""; WorkingDir: "{app}"; Description: "Ouvrir Argoveil"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; fichiers fabriqués par Python
Type: filesandordirs; Name: "{app}\app\__pycache__"
Type: filesandordirs; Name: "{app}\cycle\__pycache__"
Type: filesandordirs; Name: "{app}\cycle\bibliotheques"
Type: filesandordirs; Name: "{app}\moteur\__pycache__"
