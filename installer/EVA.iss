#define EvaVersion "5.3.3"
#define EvaTaskbarId "ProyectoEVA.EVA"
#ifndef EvaPackageDir
  #define EvaPackageDir "..\dist\EVA"
#endif

[Setup]
AppId={{E309CE4B-B939-4EAB-A008-6202CCA1CA85}
AppName=EVA
AppVersion={#EvaVersion}
AppPublisher=Proyecto EVA
DefaultDirName={localappdata}\Programs\EVA
DefaultGroupName=EVA
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0
UninstallDisplayIcon={app}\EVA.exe
OutputDir=..\dist
OutputBaseFilename=EVA-Instalador-Windows-x64
WizardStyle=modern
SetupIconFile=..\EVA_Hologram_Face_V1\assets\eva.ico
Compression=lzma2/fast
SolidCompression=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; Flags: unchecked

[Files]
Source: "{#EvaPackageDir}\EVA.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#EvaPackageDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\EVA"; Filename: "{app}\EVA.exe"; WorkingDir: "{app}"; IconFilename: "{app}\_internal\assets\eva.ico"; AppUserModelID: "{#EvaTaskbarId}"
Name: "{autodesktop}\EVA"; Filename: "{app}\EVA.exe"; WorkingDir: "{app}"; IconFilename: "{app}\_internal\assets\eva.ico"; AppUserModelID: "{#EvaTaskbarId}"; Tasks: desktopicon

[Run]
Filename: "{app}\EVA.exe"; Description: "Abrir EVA"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent
