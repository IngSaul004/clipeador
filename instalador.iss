; Instalador de Windows (Inno Setup) - Clipeador by QuttaDev
; Lo compila GitHub Actions:  iscc /DMyVersion=1.0.0 instalador.iss

#ifndef MyVersion
  #define MyVersion "1.0.0"
#endif

[Setup]
AppId={{22A01B24-2248-40EA-9E90-4950C0639E20}
AppName=Clipeador
AppVersion={#MyVersion}
AppPublisher=QuttaDev
AppPublisherURL=https://github.com/IngSaul004/clipeador
DefaultDirName={autopf}\QuttaDev\Clipeador
DefaultGroupName=QuttaDev
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=salida
OutputBaseFilename=Clipeador-QuttaDev-Instalador-v{#MyVersion}
SetupIconFile=recursos\icono.ico
UninstallDisplayIcon={app}\Clipeador.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
; cierra la app abierta antes de reemplazar archivos (actualizaciones)
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[InstallDelete]
; en una actualizacion completa, borrar el motor y el codigo viejos antes de copiar los nuevos
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\codigo"

[Files]
Source: "dist\Clipeador\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Clipeador"; Filename: "{app}\Clipeador.exe"
Name: "{group}\Desinstalar Clipeador"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Clipeador"; Filename: "{app}\Clipeador.exe"; Tasks: escritorio

[Run]
Filename: "{app}\Clipeador.exe"; Description: "Abrir Clipeador"; Flags: nowait postinstall skipifsilent
; en una actualizacion automatica (modo silencioso) la app se vuelve a abrir sola
Filename: "{app}\Clipeador.exe"; Flags: nowait; Check: WizardSilent
