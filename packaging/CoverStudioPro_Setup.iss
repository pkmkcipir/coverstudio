; ==============================================================================
; Inno Setup 6 Script — Installer Resmi Windows 11 (x64)
; Menghasilkan: installer_output\CoverStudioPro_Setup_Win11_x64.exe
; ==============================================================================

#define MyAppName "CoverStudio Pro AI"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "CoverStudio Audio"
#define MyAppExeName "CoverStudioPro.exe"

[Setup]
AppId={{8D6B2A1E-9C4F-4E7A-9B31-5A8F1C2D4E90}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=..\installer_output
OutputBaseFilename=CoverStudioPro_Setup_Win11_x64
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Buat ikon pintasan di Desktop Windows 11"; GroupDescription: "Pintasan Tambahan:"; Flags: checkedonce

[Files]
Source: "..\dist\CoverStudioPro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\app_icon.ico"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\app_icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Jalankan {#MyAppName} sekarang"; Flags: nowait postinstall skipifsilent
