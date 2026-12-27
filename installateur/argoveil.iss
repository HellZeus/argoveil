; Fabriqué par installateur\fabriquer.py (il donne Version, Source et Sortie). Installe pour la personne seule : aucun droit d'administrateur.
[Setup]
AppId={{6B0C1C5E-5C0B-4F0B-9E52-A7601A0F2D11}
AppName=Argoveil
AppVersion={#Version}
AppPublisher=Argoveil
DefaultDirName={localappdata}\Programs\Argoveil
DisableProgramGroupPage=yes
DisableDirPage=no
DisableWelcomePage=no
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
; la langue de Windows est proposée ; ni français ni anglais : la première de la liste
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
fr.WelcomeLabel1=Bienvenue dans Argoveil
fr.WelcomeLabel2=Argoveil regarde des tutoriels pour toi, vérifie ce qu'ils disent et range le tout dans ta base.%n%nAu premier lancement, Argoveil te proposera d'installer le moteur vidéo : 11 à 18 Go à télécharger. Garde au moins 25 Go libres.%n%nL'analyse des vidéos demande une carte graphique NVIDIA d'au moins 6 Go, ou AMD d'au moins 8 Go. Sans elle, Argoveil propose la version légère. Il regarde ta carte au premier lancement, sans rien envoyer sur internet.%n%nArgoveil travaille seulement quand sa fenêtre est ouverte.
fr.FinishedLabel=Argoveil est installé. Ta base reste sur ton PC : une mise à jour ou une désinstallation n'y touche pas. Tu peux la sauvegarder à tout moment dans l'onglet « Réglages ».
en.WelcomeLabel1=Welcome to Argoveil
en.WelcomeLabel2=Argoveil watches tutorials for you, checks what they say and stores it all in your own base.%n%nOn first launch, Argoveil will offer to install the video engine: 11 to 18 GB to download. Keep at least 25 GB free.%n%nVideo analysis needs an NVIDIA graphics card with at least 6 GB, or an AMD one with at least 8 GB. Without one, Argoveil offers the light version. It checks your card on first launch, without sending anything over the internet.%n%nArgoveil only works while its window is open.
en.FinishedLabel=Argoveil is installed. Your base stays on your PC: updating or uninstalling does not touch it. You can back it up at any time in the "Settings" tab.

[CustomMessages]
fr.IconeBureau=Mettre une icône sur le bureau
en.IconeBureau=Put an icon on the desktop
fr.Ouvrir=Ouvrir Argoveil
en.Ouvrir=Open Argoveil
fr.CheminLong=Le chemin du dossier d'Argoveil est trop long pour une mise à jour sûre. Rien n'a été changé.
en.CheminLong=The path of the Argoveil folder is too long for a safe update. Nothing was changed.
fr.CopieImpossible=Argoveil ne peut pas préparer la mise à jour (disque plein ou fichier bloqué). Rien n'a été changé.
en.CopieImpossible=Argoveil cannot prepare the update (disk full or file locked). Nothing was changed.
fr.PreparationImpossible=Argoveil ne peut pas préparer la mise à jour. Rien n'a été changé.
en.PreparationImpossible=Argoveil cannot prepare the update. Nothing was changed.
fr.EffacerMoteur=Effacer aussi le moteur vidéo et ses IA ?
en.EffacerMoteur=Also delete the video engine and its AI models?
fr.EffacerIncomplet=L'installation du moteur vidéo semble incomplète. Effacer aussi les fichiers du moteur ?
en.EffacerIncomplet=The video engine installation looks incomplete. Also delete the engine files?
fr.BaseIntacte=Ta base n'est pas touchée.
en.BaseIntacte=Your base is not touched.
fr.MoteurRetire=Les fichiers du moteur ont été retirés.
en.MoteurRetire=The engine files have been removed.
fr.MoteurReste=Certains fichiers ou dossiers du moteur sont encore sur ton PC :
en.MoteurReste=Some engine files or folders are still on your PC:

[Tasks]
Name: "bureau"; Description: "{cm:IconeBureau}"

[InstallDelete]
; restes d'une copie coupée
Type: files; Name: "{app}\is-*.tmp"; BeforeInstall: FermerArgoveil
; avant la 0.9.0 : lancement caché au démarrage de Windows ; remplacé par le démarrage réduit, choisi dans ses réglages
Type: files; Name: "{userstartup}\Argoveil.lnk"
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

[Run]
; ancienne tâche planifiée « Argoveil » (lancement caché) : retirée à chaque installation ou mise à jour ; absente, rien ne se passe
Filename: "{sys}\schtasks.exe"; Parameters: "/Delete /TN ""Argoveil"" /F"; Flags: runhidden
Filename: "{app}\python\pythonw.exe"; Parameters: "-X utf8 ""{app}\app\serveur.py"""; WorkingDir: "{app}"; Description: "{cm:Ouvrir}"; Flags: nowait postinstall skipifsilent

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

// Windows ne ferme que les programmes ouverts quand il dresse sa liste, et seulement si la personne est d'accord. Un programme d'Argoveil lancé
// juste après, ou gardé par une IA reliée, bloquait l'effacement de python\*.dll (« code 5 »). Ici : tout Python de CE dossier, jamais un autre.
procedure FermerArgoveil;
var
  Wmi, Liste, Un: Variant;
  Dossier: String;
  I, Tour, Calme: Integer;
  Trouve: Boolean;
begin
  Dossier := Lowercase(ExpandConstant('{app}\python\'));
  if not DirExists(Dossier) then exit;  // première installation
  Calme := 0;
  try
    Wmi := CreateOleObject('WbemScripting.SWbemLocator');
    Wmi := Wmi.ConnectServer('.', 'root\cimv2');
    for Tour := 1 to 40 do  // 20 s d'attente au plus ; fini quand deux regards de suite ne trouvent rien
    begin
      Trouve := False;
      Liste := Wmi.ExecQuery('SELECT * FROM Win32_Process WHERE Name = "python.exe" OR Name = "pythonw.exe"');
      for I := 0 to Liste.Count - 1 do
      try
        Un := Liste.ItemIndex(I);
        if not VarIsNull(Un.ExecutablePath) then
          if Pos(Dossier, Lowercase(Un.ExecutablePath)) = 1 then
          begin
            Trouve := True;
            Log('Argoveil encore ouvert, fermé : ' + IntToStr(Un.ProcessId));
            Un.Terminate();
          end;
      except  // déjà fini entre la liste et ici
      end;
      if Trouve then Calme := 0 else Calme := Calme + 1;
      if Calme >= 2 then exit;
      Sleep(500);
    end;
  except
    Log('Fermeture d''Argoveil : ' + GetExceptionMessage);  // Inno Setup demandera « Recommencer », comme avant
  end;
end;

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
    Result := CustomMessage('CheminLong');
    exit;
  end;
  if CompareText(ExpandConstant('{srcexe}'), Copie) <> 0 then
    if not CopierFichier(ExpandConstant('{srcexe}'), Copie, False) then
    begin
      Result := CustomMessage('CopieImpossible');
      exit;
    end;
  if not RegWriteStringValue(HKCU, Cle, Nom, Commande) then
    Result := CustomMessage('PreparationImpossible');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep <> ssPostInstall then exit;
  RegDeleteValue(HKCU, Cle, Nom);
  DeleteFile(ExpandConstant('{app}\reparation.exe'));  // impossible si c'est elle qui tourne : effacée à la mise à jour suivante
end;

function Attributs(Chemin: String): DWORD; external 'GetFileAttributesW@kernel32.dll stdcall';

function LireCheminMoteur: String;
var
  Texte: AnsiString;
begin
  Result := '';
  // l'application écrit ce chemin en UTF-8 : sans ce décodage, un accent serait mal lu
  if LoadStringFromFile(ExpandConstant('{app}\donnees\moteur_video.txt'), Texte) then
    Result := Trim(UTF8Decode(Texte));
end;

function DansDonneesOuLien(Chemin: String): Boolean;
var
  NomDossier: String;
  Bits: DWORD;
begin
  NomDossier := ExtractFileName(Chemin);
  Bits := Attributs(Chemin);
  Result := (CompareText(NomDossier, 'donnees') = 0) or
    (NomDossier <> Trim(NomDossier)) or
    (Copy(NomDossier, Length(NomDossier), 1) = '.') or
    (Bits = $FFFFFFFF) or ((Bits and $400) <> 0);
end;

function RetirerMoteur(Chemin: String; Restes: TStringList): Boolean;
var
  Bits: DWORD;
  Erreur: Integer;
  Entree: TFindRec;
begin
  Bits := Attributs(Chemin);
  if Bits = $FFFFFFFF then
  begin
    Erreur := DLLGetLastError;
    Result := (Erreur = 2) or (Erreur = 3);
  end
  else if DansDonneesOuLien(Chemin) then
    Result := False
  else if (Bits and $10) = 0 then
    Result := DeleteFile(Chemin)
  else
  begin
    Result := True;
    if FindFirst(Chemin + '\*', Entree) then
    try
      repeat
        if (Entree.Name <> '.') and (Entree.Name <> '..') then
          if not RetirerMoteur(Chemin + '\' + Entree.Name, Restes) then
            Result := False;
      until not FindNext(Entree);
    finally
      FindClose(Entree);
    end;
    if not Result then exit;
    Result := RemoveDir(Chemin);
  end;
  if not Result and (Restes.Count < 3) then
    Restes.Add(Chemin);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Dossier, Parent, Message: String;
  Restes: TStringList;
begin
  if CurUninstallStep <> usUninstall then exit;
  FermerArgoveil;  // réduit près de l'horloge, il tourne sans fenêtre et garderait ses fichiers ouverts
  RegDeleteValue(HKCU, Cle, Nom);
  RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Argoveil');  // case « Ouvrir Argoveil quand Windows démarre »
  Dossier := LireCheminMoteur;
  if (ExtractFileDrive(Dossier) = '') or
     (Pos(AddBackslash(ExtractFileDrive(Dossier)), Dossier) <> 1) then exit;
  Dossier := RemoveBackslashUnlessRoot(ExpandFileName(Dossier));
  if not DirExists(Dossier) or (ExtractFileDir(Dossier) = Dossier) then exit;
  if Pos(Lowercase(AddBackslash(Dossier)), Lowercase(ExpandConstant('{app}\'))) = 1 then exit;
  Parent := Dossier;
  while (Parent <> '') and (Parent <> ExtractFileDir(Parent)) do
  begin
    if DansDonneesOuLien(Parent) then exit;
    Parent := ExtractFileDir(Parent);
  end;

  // sans la marque ni le fichier d'étapes d'Argoveil, ce dossier n'est pas à nous : on n'y touche pas
  if not FileExists(Dossier + '\code\argoveil_moteur.json') and not FileExists(Dossier + '\etapes.json') then exit;
  if FileExists(Dossier + '\code\argoveil_moteur.json') then
    Message := CustomMessage('EffacerMoteur')
  else
    Message := CustomMessage('EffacerIncomplet');
  if SuppressibleMsgBox(Message + #13#10 + Dossier + #13#10 + CustomMessage('BaseIntacte'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) <> IDYES then exit;

  Restes := TStringList.Create;
  try
    // seulement ce qu'Argoveil y a mis ; le dossier lui-même ne part que s'il est vide
    RetirerMoteur(Dossier + '\code', Restes);
    RetirerMoteur(Dossier + '\python312', Restes);
    RetirerMoteur(Dossier + '\ffmpeg', Restes);
    RetirerMoteur(Dossier + '\node', Restes);
    RetirerMoteur(Dossier + '\telechargements', Restes);
    RetirerMoteur(Dossier + '\etapes.json', Restes);
    if Restes.Count = 0 then
    begin
      RemoveDir(Dossier);
      SuppressibleMsgBox(CustomMessage('MoteurRetire'), mbInformation, MB_OK, IDOK);
    end
    else
      SuppressibleMsgBox(CustomMessage('MoteurReste') + #13#10 +
        Restes.Text, mbError, MB_OK, IDOK);
  finally
    Restes.Free;
  end;
end;
