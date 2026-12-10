; Receta del instalador (Inno Setup). Se usa desde crear_instalador.ps1
#define Version "0.1.0"

[Setup]
AppId={{7C0B6C2E-4E0B-4C0E-9B7D-2D6C1A9F5E31}
AppName=IisaRAW
AppVersion={#Version}
AppPublisher=issabelmartinezcastro-06
; Se instala solo para tu usuario: no pide permisos de administrador
PrivilegesRequired=lowest
DefaultDirName={autopf}\IisaRAW
DisableProgramGroupPage=yes
LicenseFile=LICENSE
SetupIconFile=icono.ico
UninstallDisplayIcon={app}\IisaRAW.exe
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
OutputDir=instalador
OutputBaseFilename=Instalar IisaRAW

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Al actualizar, quita las piezas de la version anterior
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\IisaRAW\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE"; DestDir: "{app}"

[Icons]
Name: "{autoprograms}\IisaRAW"; Filename: "{app}\IisaRAW.exe"; AppUserModelID: "iisacasstro.IisaRAW"
Name: "{autodesktop}\IisaRAW"; Filename: "{app}\IisaRAW.exe"; AppUserModelID: "iisacasstro.IisaRAW"; Tasks: escritorio

[Run]
Filename: "{app}\IisaRAW.exe"; Description: "{cm:LaunchProgram,IisaRAW}"; Flags: nowait postinstall skipifsilent
