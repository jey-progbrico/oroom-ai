; Recette Inno Setup de l'installateur d'Oroom. Ne pas lancer à la main : passer par construire.py,
; qui prépare installateur\construit\ puis appelle ISCC avec Version, Construit et Sortie.

#ifndef Version
  #define Version "0.0"
#endif
#ifndef Construit
  #define Construit "construit"
#endif
#ifndef Sortie
  #define Sortie "sortie"
#endif

[Setup]
AppId={{3F6C2A91-8D4E-4B7A-A1C5-6E2F9B0D7C34}
AppName=Oroom AI
AppVersion={#Version}
AppVerName=Oroom AI {#Version}
AppPublisher=SOBRIK
VersionInfoVersion={#Version}
VersionInfoProductName=Oroom AI
DefaultDirName={localappdata}\Programs\Oroom
DisableDirPage=no
ChangesEnvironment=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#Sortie}
OutputBaseFilename=Installer-Oroom-AI-{#Version}
SetupIconFile={#Construit}\interface\icone.ico
UninstallDisplayIcon={app}\interface\icone.ico
UninstallDisplayName=Oroom AI
LicenseFile=conditions.txt
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=no
CloseApplications=yes
RestartApplications=no
WizardSmallImageFile={#Construit}\interface\logo.png

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "bureau"; Description: "Mettre un raccourci Oroom AI sur le bureau"; GroupDescription: "Raccourcis :"
Name: "internet"; Description: "Recherche sur Internet (DuckDuckGo) quand une question a besoin d'infos récentes"; GroupDescription: "Connexions à Internet (modifiables ensuite dans Paramètres › Confidentialité) :"
Name: "majauto"; Description: "Me prévenir quand une nouvelle version d'Oroom AI est disponible (GitHub)"; GroupDescription: "Connexions à Internet (modifiables ensuite dans Paramètres › Confidentialité) :"

[InstallDelete]
; Mise à jour : on repart d'un Python et d'une interface propres (aucune donnée perso dedans).
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\interface"
; Ancien nom des raccourcis (« Oroom » → « Oroom AI »)
Type: files; Name: "{userprograms}\Oroom.lnk"
Type: files; Name: "{userdesktop}\Oroom.lnk"; Tasks: bureau

[Files]
Source: "{#Construit}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Oroom AI"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\lancer.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\interface\icone.ico"; AppUserModelID: "SOBRIK.Oroom"; Comment: "Tes IA locales, gratuites et privées"
Name: "{userdesktop}\Oroom AI"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\lancer.pyw"""; WorkingDir: "{app}"; IconFilename: "{app}\interface\icone.ico"; AppUserModelID: "SOBRIK.Oroom"; Comment: "Tes IA locales, gratuites et privées"; Tasks: bureau

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\lancer.pyw"""; WorkingDir: "{app}"; Description: "Ouvrir Oroom AI maintenant"; Flags: postinstall nowait skipifsilent
; Mise à jour lancée depuis Oroom (/SILENT /MAJ) : Oroom se rouvre tout seul à la fin
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\lancer.pyw"""; WorkingDir: "{app}"; Flags: nowait; Check: EstMiseAJour

[UninstallDelete]
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\__pycache__"

[Code]
var
  PageOllama: TInputOptionWizardPage;
  PageIA: TInputDirWizardPage;
  DossierIAPropose: Boolean;
  Telechargement: TDownloadWizardPage;

{ Oroom installé ailleurs que dans le dossier personnel (ex. E:\Oroom) : Ollama va à côté (E:\Ollama). }
function DossierOllama: String;
begin
  if Pos(LowerCase(ExpandConstant('{localappdata}')), LowerCase(ExpandConstant('{app}'))) = 1 then
    Result := ExpandConstant('{localappdata}\Programs\Ollama')
  else
    Result := ExtractFileDir(ExpandConstant('{app}')) + '\Ollama';
end;

function EstMiseAJour: Boolean;
begin
  Result := Pos('/MAJ', UpperCase(GetCmdTail)) > 0;
end;

function OllamaPresent: Boolean;
begin
  Result := FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe'))
         or FileExists(ExpandConstant('{commonpf64}\Ollama\ollama.exe'))
         or FileExists(DossierOllama + '\ollama.exe');
end;

{ Arrête Oroom s'il tourne (tous les programmes lancés depuis son dossier). }
procedure ArreterOroom;
var
  Dossier: String;
  Code: Integer;
begin
  Dossier := ExpandConstant('{app}');
  StringChangeEx(Dossier, '''', '''''', True);
  Exec('powershell.exe', '-NoProfile -NonInteractive -Command "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like ''' + Dossier + '\*'' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"',
       '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

procedure InitializeWizard;
begin
  PageOllama := CreateInputOptionPage(wpSelectTasks, 'Moteur Ollama',
    'Oroom a besoin du moteur gratuit Ollama pour faire tourner les IA.',
    'Ollama n''est pas encore installé sur ce PC. L''installateur peut le télécharger depuis ollama.com (environ 1 Go) et l''installer pour toi.' + #13#10#13#10 +
    'Sans Ollama, Oroom s''ouvrira mais ne pourra pas répondre.', False, False);
  PageOllama.Add('Télécharger et installer Ollama maintenant');
  PageOllama.Values[0] := True;
  PageIA := CreateInputDirPage(PageOllama.ID, 'Où ranger les IA ?',
    'Chaque IA pèse plusieurs Go : choisis un disque qui a de la place.',
    'Les IA que tu téléchargeras seront rangées dans ce dossier (le moteur Ollama l''utilisera aussi). ' +
    'Tu pourras le changer plus tard dans Paramètres › Avancé.', False, '');
  PageIA.Add('');
  Telechargement := CreateDownloadPage('Téléchargement d''Ollama', 'Patiente pendant le téléchargement du moteur Ollama…', nil);
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = PageOllama.ID) and OllamaPresent;
end;

{ Dossier des IA proposé : celui déjà réglé (OLLAMA_MODELS), sinon le disque choisi pour Oroom, sinon celui d'Ollama. }
procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = PageIA.ID) and not DossierIAPropose then
  begin
    DossierIAPropose := True;
    if GetEnv('OLLAMA_MODELS') <> '' then
      PageIA.Values[0] := GetEnv('OLLAMA_MODELS')
    else if CompareText(ExtractFileDrive(ExpandConstant('{app}')), ExtractFileDrive(ExpandConstant('{%USERPROFILE}'))) <> 0 then
      PageIA.Values[0] := ExtractFileDrive(ExpandConstant('{app}')) + '\Oroom IA'
    else
      PageIA.Values[0] := ExpandConstant('{%USERPROFILE}\.ollama\models');
  end;
end;

function InstallerOllama: Boolean;
begin
  Result := (not OllamaPresent) and PageOllama.Values[0];
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if (CurPageID = wpReady) and InstallerOllama then
  begin
    Telechargement.Clear;
    Telechargement.Add('https://ollama.com/download/OllamaSetup.exe', 'OllamaSetup.exe', '');
    Telechargement.Show;
    try
      try
        Telechargement.Download;
      except
        if Telechargement.AbortedByUser then
          Result := False
        else
          Result := MsgBox('Le téléchargement d''Ollama a échoué (' + GetExceptionMessage + ').' + #13#10#13#10 +
            'Continuer sans Ollama ? Tu pourras l''installer plus tard depuis ollama.com.', mbError, MB_YESNO) = IDYES;
        PageOllama.Values[0] := False;
      end;
    finally
      Telechargement.Hide;
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  ArreterOroom;
  Result := '';
end;

function OuiNon(Tache: String): String;
begin
  if WizardIsTaskSelected(Tache) then Result := 'true' else Result := 'false';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  { Dossier des IA (pas lors d'une mise à jour silencieuse : on garde celui déjà réglé). Variable OLLAMA_MODELS de
    l'utilisateur, lue par Ollama et par Oroom ; seulement si elle change quelque chose. }
  if (CurStep = ssPostInstall) and not WizardSilent and (PageIA.Values[0] <> '') and
     ((GetEnv('OLLAMA_MODELS') <> '') or (CompareText(PageIA.Values[0], ExpandConstant('{%USERPROFILE}\.ollama\models')) <> 0)) then
  begin
    ForceDirectories(PageIA.Values[0]);
    RegWriteExpandStringValue(HKEY_CURRENT_USER, 'Environment', 'OLLAMA_MODELS', PageIA.Values[0]);
  end;
  if CurStep = ssPostInstall then   { choix « Connexions à Internet », lus par Oroom (serveur.py : choix_installation) }
    SaveStringToFile(ExpandConstant('{app}\config\installation.json'),
      '{"recherche_internet": ' + OuiNon('internet') + ', "verifier_mises_a_jour": ' + OuiNon('majauto') + '}', False);
  if (CurStep = ssPostInstall) and InstallerOllama and FileExists(ExpandConstant('{tmp}\OllamaSetup.exe')) then
  begin
    WizardForm.StatusLabel.Caption := 'Installation du moteur Ollama… (une à deux minutes)';
    if not Exec(ExpandConstant('{tmp}\OllamaSetup.exe'), '/VERYSILENT /NORESTART /SUPPRESSMSGBOXES /DIR="' + DossierOllama + '"', '', SW_SHOW, ewWaitUntilTerminated, Code)
       or (Code <> 0) then
      MsgBox('L''installation d''Ollama n''a pas abouti (code ' + IntToStr(Code) + '). Tu pourras l''installer plus tard depuis ollama.com.', mbError, MB_OK);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    ArreterOroom;
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
  begin
    if MsgBox('Supprimer aussi tes conversations, tes réglages, ta mémoire et tes brouillons ?' + #13#10#13#10 +
              'Réponds Non pour les retrouver si tu réinstalles Oroom plus tard.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      DelTree(ExpandConstant('{app}'), True, True, True);
      DelTree(ExpandConstant('{localappdata}\Oroom'), True, True, True);
    end;
    MsgBox('Oroom est désinstallé.' + #13#10#13#10 +
           'Le moteur Ollama et les IA téléchargées restent sur le PC : tu peux les enlever dans Paramètres Windows › Applications.', mbInformation, MB_OK);
  end;
end;
