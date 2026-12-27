#define MyAppName "Reza VPN"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Reza"

[Setup]
AppId={{C7D01C5E-43B8-4E05-934B-73F7CFE3D73A}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Reza VPN
DefaultGroupName=Reza VPN
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist
OutputBaseFilename=RezaVPN-Setup
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
WizardStyle=modern
SetupIconFile=build-assets\reza-vpn-icon.ico
UninstallDisplayIcon={app}\RezaVPN.exe
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "dist\RezaVPN.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Reza VPN"; Filename: "{app}\RezaVPN.exe"
Name: "{autodesktop}\Reza VPN"; Filename: "{app}\RezaVPN.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\RezaVPN.exe"; Description: "Launch Reza VPN"; Flags: postinstall nowait skipifsilent
