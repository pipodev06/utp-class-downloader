; Instalador de Windows (Inno Setup 6). Lo compila scripts/construir.py con /DAppVersion=X.Y.Z.
; Se instala en la carpeta del usuario: no pide permisos de administrador y el actualizador
; de la app puede reinstalar encima en modo silencioso.

#ifndef AppVersion
  #error Falta /DAppVersion=X.Y.Z
#endif
#define AppName "UTP Class Downloader"
#define AppExe "UTP Class Downloader.exe"

[Setup]
; AppId fijo: identifica la app entre versiones (no cambiarlo o cada versión se instala aparte)
AppId={{CDD78B41-7387-413D-86CF-3EF8286E6ED7}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=pipodev06
AppPublisherURL=https://github.com/pipodev06/utp-class-downloader
AppUpdatesURL=https://github.com/pipodev06/utp-class-downloader/releases
DefaultDirName={localappdata}\Programs\{#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=UTP-Class-Downloader-Setup-{#AppVersion}
SetupIconFile=..\recursos\icono.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; librerías de la versión anterior: se reemplazan enteras para no dejar restos
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: escritorio

[Run]
; también en modo silencioso: así la app se vuelve a abrir sola después de actualizarse
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall
