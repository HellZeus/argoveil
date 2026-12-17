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
; une mise à jour commencée va au bout : l'ancienne version est déjà effacée
AllowCancelDuringInstall=no

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
fr.WelcomeLabel2=Argoveil regarde des tutoriels pour toi, vérifie ce qu'ils disent et range le tout dans ta base.%n%nIl te faut une carte graphique NVIDIA (6 Go au moins) et environ 25 Go libres.%n%nAu premier lancement, Argoveil te proposera de télécharger le moteur qui regarde les vidéos et ses IA (10 à 17 Go).
fr.FinishedLabel=Argoveil est installé. Ta base se trouve dans le dossier « donnees », à côté du logiciel. Une mise à jour ou une désinstallation n'y touche pas.

[Tasks]
Name: "bureau"; Description: "Mettre une icône sur le bureau"
Name: "demarrage"; Description: "Lancer Argoveil quand Windows démarre (il travaille sans ouvrir sa fenêtre)"

[InstallDelete]
; restes d'une copie coupée
Type: files; Name: "{app}\is-*.tmp"
Type: filesandordirs; Name: "{app}\docs"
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
Name: "{userstartup}\Argoveil"; Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\serveur.py"" --discret"; WorkingDir: "{app}"; IconFilename: "{app}\argoveil.ico"; Tasks: demarrage

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\serveur.py"""; WorkingDir: "{app}"; Description: "Ouvrir Argoveil"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\reparation.exe"
; fichiers fabriqués par Python
Type: filesandordirs; Name: "{app}\app\__pycache__"
Type: filesandordirs; Name: "{app}\app\epreuve\__pycache__"
Type: filesandordirs; Name: "{app}\cycle\__pycache__"
Type: filesandordirs; Name: "{app}\cycle\bibliotheques"
Type: filesandordirs; Name: "{app}\moteur\__pycache__"

[Code]
// Mise à jour : si le PC s'éteint au milieu, Windows relance une copie de ce programme à la prochaine ouverture de session, et elle finit le travail.
const
  Cle = 'Software\Microsoft\Windows\CurrentVersion\RunOnce';
  Nom = '!ArgoveilReparation';  // « ! » : Windows n'oublie la réparation qu'une fois finie

// la fonction CopyFile d'Inno Setup refuse de copier l'installateur en cours : celle de Windows l'accepte
function CopierFichier(Source, Cible: String; SaufSiExiste: BOOL): BOOL; external 'CopyFileW@kernel32.dll stdcall';

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Copie, Commande: String;
begin
  Result := '';
  if not FileExists(ExpandConstant('{app}\app\serveur.py')) and not FileExists(ExpandConstant('{app}\reparation.exe')) then exit;  // première installation
  Copie := ExpandConstant('{app}\reparation.exe');
  Commande := '"' + Copie + '" /SILENT /SUPPRESSMSGBOXES /NORESTART /DIR="' + ExpandConstant('{app}') + '"';
  if Length(Commande) > 260 then  // limite de Windows
  begin
    Result := 'Le chemin du dossier d''Argoveil est trop long pour une mise à jour sûre. Rien n''a été changé.';
    exit;
  end;
  if CompareText(ExpandConstant('{srcexe}'), Copie) <> 0 then
    if not CopierFichier(ExpandConstant('{srcexe}'), Copie, False) then
    begin
      Result := 'Argoveil ne peut pas préparer la mise à jour (disque plein ou fichier bloqué). Rien n''a été changé.';
      exit;
    end;
  if not RegWriteStringValue(HKCU, Cle, Nom, Commande) then
    Result := 'Argoveil ne peut pas préparer la mise à jour. Rien n''a été changé.';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then exit;
  RegDeleteValue(HKCU, Cle, Nom);
  DeleteFile(ExpandConstant('{app}\reparation.exe'));  // impossible si c'est elle qui tourne : effacée à la mise à jour suivante
end;

// Le moteur vidéo (environ 20 Go) est hors du dossier du logiciel : on demande avant de l'effacer, et seulement s'il porte notre marque.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Texte: AnsiString;
  Dossier: String;
begin
  if CurUninstallStep <> usUninstall then exit;
  RegDeleteValue(HKCU, Cle, Nom);
  if not LoadStringFromFile(ExpandConstant('{app}\donnees\moteur_video.txt'), Texte) then exit;
  Dossier := Trim(String(Texte));
  if not FileExists(Dossier + '\code\argoveil_moteur.json') then exit;
  if SuppressibleMsgBox('Effacer aussi le moteur vidéo et ses IA (environ 20 Go) ?' + #13#10 + Dossier + #13#10 + 'Ta base n''est pas touchée.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
  begin
    // seulement ce qu'Argoveil y a mis ; le dossier lui-même ne part que s'il est vide
    DelTree(Dossier + '\code', True, True, True);
    DelTree(Dossier + '\python312', True, True, True);
    DelTree(Dossier + '\ffmpeg', True, True, True);
    DelTree(Dossier + '\node', True, True, True);
    DelTree(Dossier + '\telechargements', True, True, True);
    DeleteFile(Dossier + '\etapes.json');
    RemoveDir(Dossier);
  end;
end;
