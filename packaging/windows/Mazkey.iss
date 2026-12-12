[Setup]
AppId={{8F3B9A12-4C7D-4E2A-9B11-5D6E8F1A2B3C}
AppName=Mazkey
AppVersion=1.2.0-beta
AppPublisher=Mazkey
; Instala en C:\Program Files\Mazkey para todos los usuarios; la configuración va al %APPDATA% de cada usuario
DefaultDirName={autopf}\Mazkey
DefaultGroupName=Mazkey
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#SourcePath}..\..\installer
OutputBaseFilename=Mazkey-Setup-1.2.0
SetupIconFile={#SourcePath}..\..\mazkey.ico
UninstallDisplayIcon={app}\Mazkey.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; Empaqueta el contenido generado por PyInstaller desde la raíz del proyecto
Source: "{#SourcePath}..\..\dist\Mazkey\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Mazkey"; Filename: "{app}\Mazkey.exe"
Name: "{autodesktop}\Mazkey"; Filename: "{app}\Mazkey.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Mazkey.exe"; Description: "{cm:LaunchProgram,Mazkey}"; Flags: nowait postinstall skipifsilent runasoriginaluser