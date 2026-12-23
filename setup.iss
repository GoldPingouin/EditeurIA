#ifndef Version
  #define Version "1.0.0"
#endif
[Setup]
AppName=Éditeur IA
AppVersion={#Version}
DefaultDirName={autopf}\EditeurIA
DefaultGroupName=Éditeur IA
PrivilegesRequired=lowest
SetupIconFile=icone.ico
UninstallDisplayIcon={app}\EditeurIA.exe
OutputBaseFilename=EditeurIA-Setup

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Files]
Source: "dist\EditeurIA.exe"; DestDir: "{app}"
Source: "installer_ia.ps1"; DestDir: "{app}"

[Tasks]
Name: "bureau"; Description: "Créer un raccourci sur le bureau"

[Icons]
Name: "{group}\Éditeur IA"; Filename: "{app}\EditeurIA.exe"
Name: "{group}\Installer les modèles IA"; Filename: "powershell.exe"; Parameters: "-ExecutionPolicy Bypass -File ""{app}\installer_ia.ps1"""
Name: "{autodesktop}\Éditeur IA"; Filename: "{app}\EditeurIA.exe"; Tasks: bureau

[Run]
Filename: "powershell.exe"; Parameters: "-ExecutionPolicy Bypass -File ""{app}\installer_ia.ps1"" -Niveau {code:Niveau}"; Description: "Télécharger Ollama et l'IA (internet requis)"; Flags: postinstall
Filename: "{app}\EditeurIA.exe"; Description: "Lancer l'éditeur"; Flags: postinstall nowait

[Code]
var Page: TInputOptionWizardPage;

procedure InitializeWizard;
begin
  Page := CreateInputOptionPage(wpSelectTasks, 'Intelligence artificielle',
    'Choisis selon ton PC', 'Niveau du modèle à télécharger :', True, False);
  Page.Add('Petit : i3/Ryzen 3, 8 Go RAM, sans carte graphique');
  Page.Add('Moyen : i5/Ryzen 5, 8 Go RAM, sans carte graphique');
  Page.Add('Bien : i7/Ryzen 7, 16 Go RAM, 2 Go VRAM');
  Page.Add('Grand : i7/Ryzen 7, 16 Go RAM, 6 à 8 Go VRAM');
  Page.SelectedValueIndex := 1;
end;

function Niveau(Param: String): String;
begin
  Result := IntToStr(Page.SelectedValueIndex + 1);
end;
